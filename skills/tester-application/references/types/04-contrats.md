# Tests de contrats et systèmes événementiels (`--type contrats`)

> Vérifier que deux services s'accordent (requêtes, réponses, messages) sans lancer tout le graphe de services. Indispensable dès qu'il y a plusieurs services ou plusieurs équipes.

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

- **Prouve** : que le fournisseur satisfait ce que chaque consommateur utilise réellement (champs, types, statuts, messages), et qu'une évolution de schéma reste compatible.
- **Ne prouve pas** : la logique métier du fournisseur, les performances, ni le comportement du système complet.

## 2. Quand l'utiliser — signaux

- Plusieurs services qui s'appellent (clients HTTP/gRPC internes, `docker-compose` à N services, monorepo multi-services).
- Front et back déployés séparément ; application mobile qui consomme une API (les vieilles versions restent installées).
- Spec OpenAPI/AsyncAPI ou fichiers `.proto` ; registre de schémas (Confluent, Apicurio).
- Kafka/RabbitMQ/SQS : producteurs et consommateurs dans des dépôts ou équipes différents.
- Incidents « le service B a renommé un champ ».

## 3. Pourquoi

- Les tests E2E sur tout le graphe deviennent lents et instables à mesure que les services se multiplient ; le contrat vérifie l'interopérabilité de façon découplée et rapide.
- **Pact** (Consumer-Driven Contract Testing) : le consommateur déclare ses attentes, le fournisseur les vérifie ; le Pact Broker et la commande `can-i-deploy` empêchent de déployer une version incompatible. Pact couvre REST, la messagerie asynchrone et gRPC via plugins (ex. pact-protobuf-plugin).
- **Bi-Directional Contract Testing (BDCT)** : compare directement les attentes du consommateur à la spec OpenAPI/AsyncAPI du fournisseur, utile quand le fournisseur ne peut pas exécuter de vérification Pact.
- **Systèmes événementiels** : quatre vérifications que les assertions synchrones ignorent : compatibilité d'évolution des schémas (avant et arrière, via Confluent Schema Registry ou Apicurio), idempotence face aux redélivrances, tolérance au désordre hors partition unique, surveillance des Dead-Letter Queues pour les échecs silencieux.

## 4. Outils par stack

| Besoin | Java | JS / TS | Python | Go | .NET |
|---|---|---|---|---|---|
| CDC | Pact JVM (JUnit 5), Spring Cloud Contract | Pact JS | pact-python | pact-go | Pact-Net (5.x, gRPC via plugin) |
| Broker | Pact Broker / PactFlow (`can-i-deploy`) | idem | idem | idem | idem |
| Spec-first | OpenAPI + BDCT, Specmatic | OpenAPI + BDCT, Specmatic | Schemathesis (voir `api`) | — | — |
| Schémas d'événements | Avro/Protobuf + Schema Registry (règles BACKWARD/FORWARD/FULL) | idem | idem | idem | idem |
| gRPC | `buf breaking` | `buf breaking` | `buf breaking` | `buf breaking` | `buf breaking` |

## 5. Procédure d'implémentation par un agent

1. **Cartographier** les paires consommateur → fournisseur (HTTP, gRPC, messages) à partir des clients et des topics.
2. Choisir l'approche : Pact si les deux équipes peuvent exécuter des tests ; BDCT si le fournisseur publie une spec fiable ; `buf breaking` pour du Protobuf.
3. **Côté consommateur** : écrire un test qui décrit l'interaction minimale réellement utilisée (seulement les champs lus), l'exécuter contre le mock Pact, publier le pacte au broker avec la version et la branche.
4. **Côté fournisseur** : vérification qui rejoue les pactes contre l'application démarrée, avec des *provider states* qui préparent les données.
5. **Messages** : contrat du message (Pact message ou schéma Avro/Protobuf) ; règle de compatibilité du registre ; tests d'idempotence, de désordre et de DLQ côté consommateur (voir `types/03-integration.md` pour l'exécution avec le vrai broker).
6. Ajouter `can-i-deploy` dans le pipeline de déploiement de chaque service.
7. Voir rouge : renommer un champ côté fournisseur → la vérification doit échouer.

## 6. Exemples

Java — consommateur Pact (JUnit 5) :

```java
@ExtendWith(PactConsumerTestExt.class)
@PactTestFor(providerName = "catalogue-service")
class CatalogueClientPactTest {

    @Pact(consumer = "panier-service")
    V4Pact produitExistant(PactDslWithProvider builder) {
        return builder
            .given("le produit SKU-1 existe")
            .uponReceiving("une demande du produit SKU-1")
                .path("/produits/SKU-1").method("GET")
            .willRespondWith()
                .status(200)
                .body(new PactDslJsonBody()
                    .stringType("sku", "SKU-1")
                    .decimalType("prix", 19.90)
                    .booleanType("disponible", true))
            .toPact(V4Pact.class);
    }

    @Test
    void lit_le_prix_du_produit(MockServer mockServer) {
        var client = new CatalogueClient(mockServer.getUrl());
        assertThat(client.produit("SKU-1").prix()).isEqualByComparingTo("19.90");
    }
}
```

Java — vérification côté fournisseur :

```java
@Provider("catalogue-service")
@PactBroker
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
class CataloguePactVerificationIT {
    @LocalServerPort int port;
    @Autowired ProduitRepository produits;

    @BeforeEach
    void cible(PactVerificationContext ctx) { ctx.setTarget(new HttpTestTarget("localhost", port)); }

    @TestTemplate
    @ExtendWith(PactVerificationInvocationContextProvider.class)
    void verifie(PactVerificationContext ctx) { ctx.verifyInteraction(); }

    @State("le produit SKU-1 existe")
    void produitExiste() { produits.save(new Produit("SKU-1", new BigDecimal("19.90"), true)); }
}
```

Pipeline — porte de déploiement :

```bash
pact-broker can-i-deploy --pacticipant panier-service --version "$GIT_SHA" --to-environment production
```

## 7. Intégration CI

- Consommateur : à chaque PR, publication du pacte (branche + SHA).
- Fournisseur : vérification à chaque PR **et** déclenchée par webhook quand un nouveau pacte est publié.
- Déploiement : `can-i-deploy` **bloquant** avant chaque mise en production ; `record-deployment` après.
- Registre de schémas : règle de compatibilité imposée ; CI qui teste la compatibilité avant publication.

## 8. Définition de « fini »

- Chaque paire consommateur → fournisseur critique a un contrat vérifié des deux côtés.
- `can-i-deploy` bloque les déploiements incompatibles.
- Les consommateurs de messages ont des tests d'idempotence, de désordre et de DLQ.

## 9. Pièges

- Mettre dans le pacte tous les champs de la réponse : le contrat devient un test fonctionnel fragile ; ne décrire que ce que le consommateur lit.
- Utiliser Pact pour tester la logique du fournisseur (c'est le rôle de ses propres tests).
- Provider states qui dépendent de données partagées → instabilité.
- Oublier les vieilles versions d'application mobile encore en circulation : garder leurs pactes actifs.

## 10. Dosage par profil

- **Startup** (monolithe ou SPA + API dans le même dépôt) : souvent inutile ; un typage partagé (OpenAPI → client généré) suffit.
- **Scale-up** : Pact ou BDCT entre services ; registre de schémas pour les événements ; `can-i-deploy` obligatoire.
- **Régulé** : + archivage des matrices de compatibilité comme preuve de non-régression d'interface.
