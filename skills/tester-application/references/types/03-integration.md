# Tests d'intégration, virtualisation et environnements éphémères (`--type integration`)

> Vérifier les interactions réelles avec bases de données, files de messages, caches et API, avec les vrais moteurs en conteneurs jetables et des API tierces simulées au niveau réseau. C'est la couche dominante des modèles trophée, nid d'abeilles et diamant.

## Sommaire
1. Ce que ça prouve (et ne prouve pas)
2. Quand l'utiliser — signaux
3. Pourquoi
4. Outils par stack
5. Procédure d'implémentation par un agent
6. Exemples
7. Intégration CI
8. Définition de « fini »
9. Pièges
10. Dosage par profil

---

## 1. Ce que ça prouve (et ne prouve pas)

- **Prouve** : que le SQL est valide sur le vrai moteur, que les migrations s'appliquent, que les transactions, verrous et contraintes se comportent comme prévu, que le client HTTP sérialise et gère erreurs et timeouts, que producteurs et consommateurs de messages fonctionnent avec le vrai broker.
- **Ne prouve pas** : le comportement à volumétrie de production, l'accord avec le vrai service tiers (seulement avec sa simulation), ni le parcours utilisateur complet.

## 2. Quand l'utiliser — signaux

- ORM ou requêtes natives (`@Query(nativeQuery = true)`, JSONB, fonctions fenêtrées, `ON CONFLICT`, `SELECT … FOR UPDATE`).
- **Base en mémoire différente de la prod** dans les dépendances de test (H2, HSQLDB, SQLite pour une prod PostgreSQL/MySQL) → P0.
- Migrations Flyway/Liquibase/Alembic/Prisma.
- Redis, Kafka, RabbitMQ, SQS, Elasticsearch, S3, SMTP utilisés par le code.
- Clients HTTP vers des API tierces (paiement, email, CRM, LLM).
- Tests de repository entièrement mockés.

## 3. Pourquoi

- H2 ne reproduit ni JSONB, ni les fonctions fenêtrées, ni les règles exactes de casse ou de verrouillage : les tests passent, la production casse.
- **Testcontainers** s'est imposé en 2026 comme le standard pragmatique : moteurs réels (PostgreSQL, Redis, Kafka, SMTP…) en conteneurs Docker jetables ; il permet de valider les migrations, les plans de requêtes et la contention de verrous.
- **WireMock** (backend) et **MSW** (Mock Service Worker, front et Node) simulent les réponses réseau tout en exerçant le vrai code client et la sérialisation, contrairement à un mock de la classe cliente.
- Les environnements de prévisualisation éphémères par PR (Platform Engineering) complètent ce niveau pour l'intégration de plusieurs services.

## 4. Outils par stack

| Besoin | Java | JS / TS | Python | Go | .NET |
|---|---|---|---|---|---|
| Moteurs réels | Testcontainers (+ `@ServiceConnection` Spring Boot 3.1+) | testcontainers-node | testcontainers-python | testcontainers-go | Testcontainers for .NET |
| HTTP tiers simulé | WireMock (module Testcontainers), MockServer | MSW, nock | respx, responses, WireMock | httptest | WireMock.Net |
| Asynchrone | Awaitility | `vi.waitFor`, `expect.poll` | `tenacity`/polling | `Eventually` (testify) | — |
| Pannes réseau | ToxiProxy (module Testcontainers) | ToxiProxy | ToxiProxy | ToxiProxy | ToxiProxy |
| Spring | `@DataJpaTest` + `@AutoConfigureTestDatabase(replace = NONE)`, `@SpringBootTest(webEnvironment = RANDOM_PORT)` | — | — | — | — |

## 5. Procédure d'implémentation par un agent

1. Vérifier que Docker est disponible en local et en CI (sinon, le signaler : prérequis de ce type).
2. Identifier les **coutures** : repositories, clients HTTP, producteurs/consommateurs. Un test d'intégration par couture critique, pas par méthode.
3. **Remplacer H2** par le moteur de prod en conteneur, même version majeure que la production. Appliquer les vraies migrations au démarrage (Flyway/Liquibase s'exécutent avec le contexte).
4. **Isoler les données** entre tests : transaction annulée, tables vidées, ou schéma par test ; ne jamais dépendre de l'ordre.
5. **Partager le conteneur** entre classes (pattern singleton / `static` + réutilisation) pour la vitesse ; `tmpfs` pour les bases.
6. Pour chaque client HTTP tiers : cas 200, 4xx, 5xx, timeout, réponse mal formée, lenteur ; vérifier les retries et le circuit breaker.
7. Pour les messages : publier, attendre le traitement avec Awaitility (jamais `sleep`), vérifier l'effet ; rejouer le même message (idempotence) ; envoyer un message invalide (DLQ).
8. Voir rouge (casser une requête ou un mapping), lancer 10 fois.
9. Séparer l'étage : Java `*IT` + Failsafe ; JS/TS projet Vitest séparé ; pytest marqueur `integration`.

## 6. Exemples

Java — Spring Boot + Testcontainers PostgreSQL avec `@ServiceConnection` :

```java
@DataJpaTest
@AutoConfigureTestDatabase(replace = AutoConfigureTestDatabase.Replace.NONE)
@Testcontainers
class CommandeRepositoryIT {

    @Container
    @ServiceConnection
    static PostgreSQLContainer<?> postgres = new PostgreSQLContainer<>("postgres:16-alpine");

    @Autowired CommandeRepository repository;

    @Test
    void trouve_les_commandes_par_attribut_jsonb() {
        repository.save(new Commande("C-1", Map.of("canal", "web")));
        repository.save(new Commande("C-2", Map.of("canal", "magasin")));

        assertThat(repository.findByCanal("web"))      // requête native jsonb
            .extracting(Commande::reference)
            .containsExactly("C-1");
    }
}
```

Java — client de paiement contre WireMock (erreur et timeout) :

```java
@WireMockTest
class PaiementClientIT {
    @Test
    void remonte_une_erreur_metier_sur_402(WireMockRuntimeInfo wm) {
        stubFor(post("/v1/charges").willReturn(aResponse().withStatus(402)
            .withHeader("Content-Type", "application/json")
            .withBody("{\"error\":\"card_declined\"}")));
        var client = new PaiementClient(wm.getHttpBaseUrl(), Duration.ofSeconds(2));

        assertThatThrownBy(() -> client.debiter("cus_1", 1000))
            .isInstanceOf(CarteRefuseeException.class);
    }

    @Test
    void abandonne_apres_le_timeout(WireMockRuntimeInfo wm) {
        stubFor(post("/v1/charges").willReturn(ok().withFixedDelay(5_000)));
        var client = new PaiementClient(wm.getHttpBaseUrl(), Duration.ofSeconds(1));

        assertThatThrownBy(() -> client.debiter("cus_1", 1000))
            .isInstanceOf(PaiementIndisponibleException.class);
    }
}
```

Java — consommateur Kafka idempotent (Awaitility) :

```java
@Test
void un_message_rejoue_n_est_traite_qu_une_fois() {
    var evt = new PaiementRecu("P-42", 1000);
    kafkaTemplate.send("paiements", evt.id(), evt);
    kafkaTemplate.send("paiements", evt.id(), evt);   // redélivrance

    await().atMost(Duration.ofSeconds(10)).untilAsserted(() ->
        assertThat(ecritures.findByPaiement("P-42")).hasSize(1));
}
```

TypeScript — MSW dans un test Vitest :

```ts
server.use(http.get("https://api.meteo.test/v1/now", () => HttpResponse.json({}, { status: 503 })));
await expect(obtenirMeteo("Paris")).resolves.toEqual({ disponible: false });
```

## 7. Intégration CI

- PR, **bloquant**, après les unitaires. Docker requis sur les runners.
- Garder l'étage sous ~10 minutes : conteneurs partagés, parallélisation par classes, `tmpfs`.
- Environnements éphémères par PR pour les tests multi-services, détruits à la fermeture.

## 8. Définition de « fini »

- Plus aucune base en mémoire substituée à un moteur différent de la prod.
- Chaque couture critique a au moins un test nominal et un test d'erreur.
- Données isolées ; 10 exécutions consécutives vertes.

## 9. Pièges

- Tests « d'intégration » qui mockent le repository : ce sont des unitaires lents.
- Image `:latest` → résultat qui change sans changement de code ; épingler la version.
- `Thread.sleep` pour attendre un consommateur → instabilité garantie.
- Un conteneur par méthode de test → CI lente.
- Simulation WireMock qui ment : la tenir alignée avec le contrat du tiers (contrats, enregistrement/rejeu, `types/04-contrats.md`).

## 10. Dosage par profil

- **Startup** : Testcontainers pour la base et le broker ; WireMock/MSW pour le paiement et l'email.
- **Scale-up** : + environnements éphémères par PR, ToxiProxy pour les pannes, contrats entre services.
- **Régulé** : + traçabilité des scénarios d'intégration aux exigences, conservation des preuves.
