# Tests fonctionnels d'API et fuzzing de spécification (`--type api`)

> Vérifier une API par son interface publique : statuts, schémas, erreurs, autorisation, pagination, idempotence. Couvre REST, GraphQL, gRPC, WebSocket/SSE et serveurs MCP.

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

- **Prouve** : que chaque route répond conformément à sa spec, refuse ce qu'elle doit refuser (validation, 401, 403, 404, 409, 429), respecte l'autorisation par objet et par fonction, et ne renvoie pas d'erreur 500 sur des entrées inattendues.
- **Ne prouve pas** : que l'interface utilisateur fonctionne, ni la tenue en charge.

## 2. Quand l'utiliser — signaux

- Contrôleurs/routes (`@RestController`, `@GetMapping`, routes Express/Fastify/Nest, FastAPI, Django REST, `.graphql`, `.proto`).
- Multi-locataire (`tenant_id`, `organization_id`), rôles, ressources appartenant à un utilisateur → tests d'autorisation **P0**.
- Spec OpenAPI/GraphQL présente → fuzzing de spec.
- API publique ou consommée par des partenaires, webhooks entrants.

## 3. Pourquoi

- Le contrôle d'accès cassé reste n°1 de l'OWASP Top 10:2025 (qui y intègre le SSRF et couvre explicitement BOLA et BFLA). Les tests BOLA à deux comptes sont parmi les plus rentables qui existent.
- Un test d'API est beaucoup plus rapide et stable qu'un E2E pour vérifier une règle exposée par le backend.
- **Schemathesis** applique le property-based testing aux schémas OpenAPI/GraphQL : il génère des centaines de requêtes et trouve les 500, les réponses non conformes au schéma et les écarts spec/implémentation (sa qualité dépend de la fraîcheur du schéma).

## 4. Outils par stack

| Besoin | Java | JS / TS | Python | Multi |
|---|---|---|---|---|
| Tests d'API en code | REST Assured, MockMvc / WebTestClient (Spring), Karate (DSL) | Supertest, Playwright `request` | httpx + pytest, FastAPI `TestClient` | — |
| Collections versionnées | — | — | — | Bruno (texte brut dans Git, MIT, local-first), Postman/Newman, Insomnia (HTTP, GraphQL, gRPC, WebSocket, SSE, MCP) |
| Fuzzing de spec | Schemathesis (CLI) | Schemathesis (CLI) | Schemathesis (bibliothèque pytest) | Schemathesis, RESTler |
| GraphQL | Spring GraphQL `HttpGraphQlTester` | Apollo `executeOperation` | `graphene` test client | — |
| gRPC | grpc-java in-process server | `@grpc/grpc-js` | `grpcio-testing` | grpcurl |

## 5. Procédure d'implémentation par un agent

1. **Inventorier les routes** (depuis le code et la spec) et marquer celles qui touchent des données d'un propriétaire, de l'argent ou de l'administration.
2. Pour chaque route critique, la **matrice minimale** :
   - succès nominal (statut, corps conforme au schéma, en-têtes) ;
   - validation : champ manquant, mauvais type, valeurs limites, taille excessive → 400/422 avec un message utile ;
   - non authentifié → 401 ;
   - authentifié sans le rôle → 403 (BFLA) ;
   - **authentifié mais propriétaire d'un autre objet / autre tenant → 403 ou 404 (BOLA)** ;
   - ressource inexistante → 404 ; conflit → 409 ; limite de débit → 429 ;
   - idempotence des POST critiques (clé d'idempotence) et des webhooks rejoués ;
   - pagination (première page, dernière, au-delà), tri, filtres.
3. Factoriser la matrice d'autorisation en test paramétré « rôle × route × attendu » plutôt que des centaines de tests copiés.
4. Lancer le **fuzzing de spec** (Schemathesis) sur l'application démarrée en local ou en CI ; corriger les 500 ; ajouter un test de non-régression pour chaque cas trouvé.
5. GraphQL : introspection désactivée en production, limites de profondeur, de complexité et de batching, autorisation dans chaque resolver, persisted queries pour les clients maîtrisés.
6. Voir rouge (retirer une vérification de propriétaire → le test BOLA échoue).

## 6. Exemples

Java — REST Assured, test BOLA à deux comptes :

```java
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
class FactureApiIT {
    @LocalServerPort int port;
    @Autowired JeuDeDonnees donnees;

    @Test
    void un_client_ne_peut_pas_lire_la_facture_d_un_autre_tenant() {
        var alice = donnees.utilisateur("alice", "tenant-A");
        var factureDeBob = donnees.facture("tenant-B");

        given().port(port).auth().oauth2(alice.jeton())
        .when().get("/api/factures/{id}", factureDeBob.id())
        .then().statusCode(anyOf(is(403), is(404)))
               .body(not(containsString(factureDeBob.montant().toString())));
    }
}
```

Java — matrice rôle × route paramétrée :

```java
@ParameterizedTest(name = "{0} {1} en tant que {2} → {3}")
@CsvSource({
    "GET,    /api/admin/utilisateurs, LECTEUR, 403",
    "GET,    /api/admin/utilisateurs, ADMIN,   200",
    "DELETE, /api/projets/P-1,        LECTEUR, 403",
    "DELETE, /api/projets/P-1,        PROPRIETAIRE, 204"
})
void respecte_la_matrice_d_autorisation(String verbe, String chemin, String role, int attendu) {
    given().port(port).auth().oauth2(donnees.jetonPour(role))
        .when().request(verbe, chemin)
        .then().statusCode(attendu);
}
```

Fuzzing de spec avec Schemathesis :

```bash
schemathesis run http://localhost:8080/v3/api-docs \
  --checks all --header "Authorization: Bearer $JETON_TEST" \
  --max-examples 200 --report junit
```

## 7. Intégration CI

- Tests d'API : PR, **bloquant** (souvent dans l'étage intégration).
- Schemathesis : PR sur les routes modifiées, ou nuit sur toute la spec ; bloquant sur les erreurs 500 et non-conformités de schéma.
- Collections Bruno/Newman : utiles en smoke post-déploiement (`types/20-deploiement-progressif.md`).

## 8. Définition de « fini »

- Chaque route critique a sa matrice minimale, dont BOLA et BFLA.
- Le fuzzing de spec passe sans 500.
- La spec est à jour (générée ou vérifiée en CI).

## 9. Pièges

- Tester seulement le chemin heureux avec un compte admin.
- Vérifier le statut mais pas l'absence de fuite dans le corps d'erreur.
- Jetons de test réels ou partagés ; toujours des comptes de test dédiés.
- Spec obsolète : le fuzzing teste une API imaginaire.

## 10. Dosage par profil

- **Startup** : matrice minimale sur les routes qui touchent des données d'utilisateurs et l'argent ; BOLA systématique.
- **Scale-up** : + Schemathesis en CI, GraphQL durci, matrice d'autorisation générée depuis la politique.
- **Régulé** : + couverture d'exigences ASVS L2/L3 tracée par test.
