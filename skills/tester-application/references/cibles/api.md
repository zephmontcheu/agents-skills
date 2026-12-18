# Cible `api` — backends, microservices, systèmes événementiels

> Services qui exposent REST, GraphQL, gRPC, WebSocket/SSE, webhooks, ou consomment et produisent des messages. Monolithes modulaires comme microservices.

## 1. Où se trouvent les risques

- Autorisation par objet et par fonction (BOLA/BFLA), multi-locataire.
- Persistance : SQL, transactions, verrous, migrations.
- Intégrations : API tierces, brokers, caches ; pannes et lenteurs de dépendances.
- Contrats entre services et avec les clients (front, mobile, partenaires).
- Charge, saturation des pools, dégradation sous pic.
- Déploiement (deux versions qui cohabitent) et observabilité.

## 2. Modèle de portefeuille recommandé

- Monolithe ou service unique riche en règles : **pyramide** (domaine en unitaire) avec un étage d'intégration réaliste.
- Microservices : **nid d'abeilles** (tests d'intégration/composant de chaque service avec Testcontainers et WireMock) + **contrats** entre services ; très peu d'E2E multi-services.

## 3. Types par ordre de priorité habituel

| Prio | Type | Pourquoi pour une API |
|---|---|---|
| P0 | `statique` | typage, nullité, règles maison (requêtes concaténées) |
| P0 | `unitaire` | domaine, validation, calculs |
| P0 | `integration` (Testcontainers, WireMock) | SQL réel, brokers, clients HTTP tiers |
| P0 | `api` (dont matrice d'autorisation BOLA/BFLA) | risque n°1 du Top 10:2025 |
| P0 | `securite` (SAST, SCA, secrets) | socle |
| P0 | `quality-gates` | portes bloquantes |
| P1 | `contrats` (Pact/BDCT, registre de schémas) | dès 2 services ou clients mobiles |
| P1 | `migrations` | si déploiement continu |
| P1 | `performance` (smoke k6 en PR, charge au merge) | régressions de latence |
| P1 | `deploiement` + `observabilite` | rayon d'impact, détection |
| P1 | `property-based` | mappers, sérialisation, calculs |
| P2 | `mutation` | domaine cœur |
| P2 | `fuzzing` | parseurs, upload, désérialisation |
| P2 | `chaos` | microservices, haute disponibilité |
| P2 | `formel` | protocoles distribués critiques |

## 4. Points spécifiques

- **Événementiel** : idempotence (même message deux fois), désordre, évolution des schémas (BACKWARD/FORWARD), DLQ surveillée ; Awaitility pour attendre les effets.
- **Webhooks entrants** : signature vérifiée, rejeu (horodatage + nonce), idempotence.
- **GraphQL** : introspection désactivée en production, limites de profondeur et de complexité, autorisation dans chaque resolver, persisted queries.
- **gRPC** : `buf breaking` en CI, deadlines testées.
- **Pagination et filtres** : limites, tri stable, curseurs invalides.
- **Erreurs** : format uniforme (RFC 9457 Problem Details), pas de trace de pile, fail-closed.

## 5. Outils par défaut (Java)

JUnit 5 + AssertJ + Mockito ; Spring Boot slices ; Testcontainers ; WireMock ; REST Assured ; Pact JVM ; Schemathesis ; jqwik ; PITest ; Gatling ou k6 ; ArchUnit ; OpenTelemetry. Voir `stacks/java.md`.
