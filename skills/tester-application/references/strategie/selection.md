# Sélection des types de tests — signaux du code → types → pourquoi

> Ce fichier est le cerveau du skill. Il transforme ce que l'on observe dans une code base en une liste courte, priorisée et justifiée de types de tests. Le script `scanner_tests.py` en applique une partie automatiquement ; l'agent confirme chaque signal en lisant le code et complète avec ce que le script ne peut pas voir (criticité métier, réglementation, historique d'incidents).

## Sommaire
1. Le raisonnement en quatre questions
2. Table des signaux → types (avec le pourquoi)
3. Tests attendus par classe de changement (mode `revue`)
4. Prioriser : risque × probabilité × coût
5. Les trois phases : avant, pendant, après la mise en production
6. Ce qu'il ne faut pas recommander
7. Formuler le « pourquoi »

---

## 1. Le raisonnement en quatre questions

Pour chaque zone de la code base, se demander :
1. **Qu'est-ce qui peut casser ici, et qu'est-ce que ça coûte ?** (argent, données, disponibilité, conformité, image)
2. **Quel est le niveau le plus bas qui détecte cette défaillance ?** Une règle de calcul → unitaire ; une requête SQL → intégration avec la vraie base ; l'accord entre deux services → contrat ; un parcours d'achat → un seul E2E.
3. **Qu'est-ce que les tests existants ne voient pas ?** (base différente de la prod, mocks qui mentent, assertions faibles, aucun test de charge, rien après le déploiement)
4. **Que peut absorber l'équipe maintenant ?** (profil, temps de CI, maturité)

## 2. Table des signaux → types (avec le pourquoi)

Chaque ligne : le signal à chercher, où le trouver, le type activé, et l'argument à donner. Priorité indicative : **P0** (à faire maintenant), **P1** (prochain lot), **P2** (trajectoire, selon profil).

### 2.1 Socle (presque toujours)

| Signal | Où le voir | Type | Pourquoi | Prio |
|---|---|---|---|---|
| Aucun linter, typage laxiste (`any`, pas de mypy, warnings ignorés) | config ESLint/tsconfig/pyproject, absence de Checkstyle/Error Prone | `statique` | Élimine une classe entière de bugs avant toute exécution, pour un coût quasi nul ; le Testing Trophy en fait le socle | P0 |
| Logique métier (calculs, règles, statuts, validation) sans test unitaire | `domain/`, `service/`, `core/`, fonctions pures | `unitaire` | Feedback en secondes, localisation précise ; la majorité des défauts se concentre dans une minorité de modules | P0 |
| Pas de CI, ou CI qui ne bloque pas | `.github/workflows`, `.gitlab-ci.yml`, `Jenkinsfile` | `quality-gates` | Une CI rapide sans porte bloquante ne fait qu'accélérer la mise en production des défauts | P0 |
| Code généré par IA en volume (agents, Copilot) | historique Git, PR volumineuses | `statique` + `mutation` + revue renforcée | Le code généré compile et paraît propre, ce qui baisse la vigilance ; les mesures publiées montrent un taux de réussite sécuritaire autour de 56 % | P1 |

### 2.2 Données et dépendances

| Signal | Où le voir | Type | Pourquoi | Prio |
|---|---|---|---|---|
| Base relationnelle, ORM, requêtes natives | JPA/Hibernate, Prisma, SQLAlchemy, `@Query`, `.sql` | `integration` (Testcontainers) | Les mocks de repository ne testent pas le SQL ; les plans de requêtes, verrous et dialectes ne se vérifient qu'avec le vrai moteur | P0 |
| Base en mémoire différente de la prod (H2, SQLite pour une prod PostgreSQL/MySQL) | dépendances de test, `application-test.yml` | `integration` | H2 ne reproduit ni JSONB, ni fonctions fenêtrées, ni la casse, ni le verrouillage : faux négatifs garantis | P0 |
| Dossier de migrations (Flyway, Liquibase, Alembic, Prisma, Knex, Rails) | `db/migration`, `changelog`, `alembic/`, `prisma/migrations` | `migrations` | Les évolutions de schéma provoquent des coupures quand deux versions du code cohabitent ou qu'un DDL pose un verrou | P0 si prod en continu, sinon P1 |
| Appels HTTP sortants vers des API tierces | Feign, RestTemplate/WebClient, Retrofit, axios/fetch, requests/httpx | `integration` (WireMock/MSW) | Exerce le vrai client HTTP et la sérialisation, simule erreurs, latence et timeouts sans dépendre du tiers | P1 |
| Cache, file, broker (Redis, Kafka, RabbitMQ, SQS, NATS) | dépendances, `@KafkaListener`, consumers | `integration` + `contrats` (événementiel) | Idempotence face aux redélivrances, désordre, évolution des schémas et DLQ ne se voient pas en test synchrone | P1 |
| Données personnelles (email, téléphone, adresse, santé, paiement) | entités, migrations, DTO | `donnees` | Copier la prod en recette est une non-conformité RGPD ; il faut des données synthétiques ou masquées | P1 |

### 2.3 Interfaces et services

| Signal | Où le voir | Type | Pourquoi | Prio |
|---|---|---|---|---|
| API exposée (contrôleurs, routes, resolvers) | `@RestController`, routes Express/Fastify, FastAPI, `.graphql`, `.proto` | `api` | Vérifie statuts, schémas, erreurs, autorisation par objet ; c'est là que se loge le risque n°1 des API (BOLA) | P0 |
| Spec OpenAPI/GraphQL disponible | `openapi.yaml`, schéma GraphQL | `api` (fuzzing de spec Schemathesis) + `contrats` (BDCT) | Génère des centaines de cas à partir du contrat, trouve les 500 et les écarts spec/implémentation | P1 |
| Plusieurs services qui s'appellent, plusieurs équipes | monorepo multi-services, `docker-compose` à N services, clients internes | `contrats` (Pact) | Les E2E sur tout le graphe deviennent lents et instables ; le contrat vérifie l'accord de façon découplée | P1 (scale-up : P0) |
| Interface web (React, Vue, Angular, templates serveur) | `src/components`, `.tsx`, `.vue`, `templates/` | `e2e` sur 5 à 10 parcours critiques | Seul niveau qui prouve qu'un utilisateur peut acheter, se connecter, payer | P1 |
| Design system, beaucoup de CSS, thèmes | Storybook, Tailwind, composants partagés | `visuel` | Chevauchements et rendus brisés invisibles au DOM | P2 (P1 si front produit) |
| Service public vendu dans l'UE, ou administration française | UI publique, mentions RGAA | `accessibilite` | Obligation légale (EAA depuis juin 2025, RGAA) ; l'automatisation ne voit qu'environ un tiers des défauts | P1 |
| Plusieurs langues ou marchés | `messages_*.properties`, `i18next`, `locales/`, `.po`, `Intl` | `i18n` | Troncatures, pluriels, RTL, devises et fuseaux cassent en silence | P1 |

### 2.4 Logique difficile

| Signal | Où le voir | Type | Pourquoi | Prio |
|---|---|---|---|---|
| Invariants naturels (sérialiser/désérialiser, encoder/décoder, trier, fusionner, convertir des montants) | `parse`/`format`, `encode`/`decode`, mappers, `BigDecimal` | `property-based` | Des centaines d'entrées générées trouvent les cas limites qu'aucun exemple écrit à la main ne couvre | P1 |
| Couverture élevée mais bugs qui passent ; module cœur critique | rapports de couverture, historique d'incidents | `mutation` | La couverture dit ce qui est exécuté, pas ce qui est vérifié ; le score de mutation prédit mieux la détection réelle | P1 sur le cœur |
| Parseur, désérialisation, upload de fichiers, protocole binaire, code natif C/C++ | parseurs maison, `ObjectInputStream`, traitement d'images/PDF | `fuzzing` | Les entrées non fiables provoquent plantages et failles que seuls des millions d'entrées mutées trouvent | P1 (P0 si C/C++ exposé) |
| Concurrence complexe, protocole distribué, consensus, réplication | verrous, `CompletableFuture`, goroutines, `tokio`, algorithmes de réplication | `formel` (TLA+, Kani, Shuttle, jcstress) | Certains bugs n'apparaissent qu'avec un entrelacement précis de dizaines d'étapes, indétectable par test | P2 (P1 si critique) |

### 2.5 Charge, déploiement et production

| Signal | Où le voir | Type | Pourquoi | Prio |
|---|---|---|---|---|
| Service exposé à Internet, pics attendus (lancement, soldes), SLA | trafic, contrat client, autoscaling | `performance` (smoke en PR, charge au merge, soak/stress la nuit) | Les régressions de latence et les fuites ne se voient qu'en charge ; il faut un modèle d'arrivée ouvert | P1 |
| Déploiement continu, conteneurs, Kubernetes | `Dockerfile`, manifestes, Helm, Argo | `deploiement` (smoke post-déploiement, rollback) | Environ 70 % des pannes viennent d'un changement : il faut borner le rayon d'impact | P1 |
| Feature flags présents | Unleash, LaunchDarkly, OpenFeature, GrowthBook, Flagsmith | `deploiement` + `ab` | Découpler déployer et exposer ; tester les deux états du flag | P1 |
| Pas d'observabilité ni d'alerte sur SLO | absence d'OpenTelemetry, Micrometer, Prometheus, Sentry | `observabilite` | Sans signal en production, aucun test Shift-Right, aucun canary automatisé, aucune expérience de chaos n'est possible | P1 |
| Microservices, dépendances réseau multiples, haute disponibilité promise | N services, retries, circuit breakers | `chaos` | Vérifier que timeouts, retries et dégradations fonctionnent vraiment, avec condition d'arrêt | P2 (scale-up P1) |
| Base de données ou fichiers de valeur | toute prod avec état | `chaos` (restauration de sauvegarde) | Une sauvegarde jamais restaurée n'est pas une sauvegarde (règle 3-2-1-1-0) | P1 |
| Décisions produit à valider sur des utilisateurs réels | outils d'expérimentation, événements analytiques | `ab` | Sans contrôle SRM ni test séquentiel, un A/B test donne des conclusions fausses | P2 |

### 2.6 Sécurité et IA

| Signal | Où le voir | Type | Pourquoi | Prio |
|---|---|---|---|---|
| Authentification, autorisation, multi-locataire, paiement | Spring Security, Passport, OAuth, `tenant_id`, Stripe | `securite` + `api` (tests d'autorisation) | Le contrôle d'accès cassé est le risque n°1 de l'OWASP Top 10:2025 | P0 |
| Dépendances tierces nombreuses, pas de SCA ni de détection de secrets | manifestes sans Dependabot/Renovate, pas de gitleaks | `securite` (SCA + secrets) | Chaîne d'approvisionnement : nouveau A03 du Top 10:2025 | P0 |
| Appels LLM, RAG, agents, MCP | SDK OpenAI/Anthropic/Gemini, LangChain, base vectorielle | `eval-ia` | Sorties probabilistes qui dérivent quand le modèle ou le corpus change ; injection de prompt n°1 du Top 10 LLM | P0 si l'IA est le produit, sinon P1 |

### 2.7 Selon la cible

| Signal | Type(s) | Référence |
|---|---|---|
| Application mobile | `e2e` natif (XCUITest/Espresso/Maestro), fermes d'appareils réels, `securite` MASVS, déploiement par paliers | `cibles/mobile.md` |
| Logiciel desktop | installation/mise à jour/rollback, signature et notarisation, matrice WebView | `cibles/desktop.md` |
| Embarqué ou critique | SIL → PIL → HIL, MC/DC, MISRA, qualification d'outils | `cibles/embarque.md` |
| Bibliothèque, SDK, CLI | `unitaire` dense, `property-based`, `mutation`, compatibilité de versions, `fuzzing` des entrées | `cibles/bibliotheque.md` |

## 3. Tests attendus par classe de changement (mode `revue`)

| Changement | Tests attendus dans la PR |
|---|---|
| Nouvelle règle métier ou correction de calcul | unitaire (cas nominal, limites, erreurs) ; property-based si invariant ; test nommé d'après le bug si correctif |
| Nouvelle route / nouveau resolver | test d'API : succès, validation, 401, 403 **avec un autre utilisateur/tenant**, 404 ; mise à jour de la spec |
| Changement d'un contrat consommé par d'autres | test de contrat (Pact) ou vérification BDCT ; compatibilité ascendante |
| Nouvelle requête SQL ou modification de repository | test d'intégration sur le vrai moteur |
| Migration de schéma | migration rétrocompatible (Expand), linter SQL, test d'application sur volumétrie |
| Nouveau consommateur de messages | idempotence (même message deux fois), message mal formé → DLQ, ordre inversé |
| Nouveau composant UI ou écran | test de composant ; axe-core ; capture visuelle si design system ; E2E seulement si parcours critique |
| Nouvelle dépendance | justification ; SCA ; vérifier qu'elle existe vraiment (paquets hallucinés par les LLM) |
| Changement de prompt, de modèle, de chunking RAG | relancer le jeu d'évaluation ; comparer aux seuils |
| Configuration de déploiement, flag | smoke post-déploiement ; test des deux états du flag ; rollback |
| Performance annoncée (« optimisation ») | mesure avant/après (benchmark JMH/k6, flamegraph différentiel) |

## 4. Prioriser : risque × probabilité × coût

Score indicatif par type candidat : **(impact × probabilité) / coût**, chacun de 1 à 3.
- **Impact** : 3 = argent, données personnelles, sécurité, disponibilité d'un parcours de revenu ; 2 = fonctionnalité importante ; 1 = confort.
- **Probabilité** : 3 = signal fort et zone souvent modifiée (`git log --format= --name-only | sort | uniq -c | sort -rn | head`) ou déjà source d'incidents ; 2 = signal présent ; 1 = hypothétique.
- **Coût** : 1 = outil déjà là, quelques heures ; 2 = nouvel outil ou nouvelle infra légère (Docker en CI) ; 3 = environnement dédié, compétences nouvelles.

Puis appliquer trois règles d'ordre :
1. **Socle avant sophistication** : statique, unitaire, intégration réaliste et portes CI passent avant mutation, chaos ou vérification formelle.
2. **Dépendances** : pas de canary automatisé sans métriques ; pas de chaos sans observabilité ni condition d'arrêt ; pas de mutation sur une suite instable ; pas d'A/B test sans détection SRM.
3. **Profil** : `profils.md` dit ce qui est attendu maintenant ; le reste passe en « trajectoire ».

## 5. Les trois phases : avant, pendant, après la mise en production

| Phase | Objectif | Types |
|---|---|---|
| **Avant** (Shift-Left) | Intercepter les défauts quand leur correction coûte peu | 1 statique · 2 unitaire · 3 intégration · 4 contrats · 5 API · 6 E2E · 7 visuel · 8 smoke/sanity/régression/UAT · 9 property-based · 10 mutation · 11 fuzzing · 12 formel · 13 performance · 14 accessibilité · 15 i18n · 16 utilisabilité/exploratoire · 17 sécurité · 18 données · 19 migrations · 25 éval IA (pré-déploiement) |
| **Pendant** (Delivery) | Borner le rayon d'impact de chaque changement | 19 migrations (Expand & Contract) · 20 déploiement progressif · 21 quality gates · 8 smoke post-déploiement |
| **Après** (Shift-Right) | Valider face aux charges, données et attaquants réels | 22 observabilité (synthétique, RUM, profilage, SLO) · 23 chaos et restauration · 24 A/B testing · 25 éval IA en production · 17 validation offensive continue |

Boucle fermée : tout incident ou anomalie trouvé « après » doit produire un test, une règle d'analyse statique ou une porte « avant ».

## 6. Ce qu'il ne faut pas recommander

- Un type sans signal dans le code ni exigence explicite (pas de tests i18n sur une application monolingue sans projet d'internationalisation).
- Des E2E pour ce qu'un test plus bas détecte (une règle de validation testée via le navigateur).
- Migrer un outil stable (Jest → Vitest) sans problème mesuré de lenteur.
- Viser 100 % de couverture : la couverture n'est pas un objectif, c'est un indicateur de zones non testées.
- De la vérification formelle ou du chaos à une équipe qui n'a pas encore de tests d'intégration fiables.
- Des retries automatiques pour « régler » des tests instables.
- Des agents QA autonomes comme porte bloquante (non déterministes, coûteux) : les garder pour l'exploration.

## 7. Formuler le « pourquoi »

Chaque justification suit le schéma **signal → défaillance possible → conséquence → ce que le test prouve → ce qu'il ne prouve pas**.

Exemple : « `OrderRepository.java:58` utilise une requête native `jsonb_extract_path` (signal). Les tests actuels tournent sur H2, qui ne connaît pas JSONB : la requête n'est jamais réellement exécutée (défaillance). Une erreur de syntaxe partirait en production et casserait la page commandes (conséquence). Un test d'intégration Testcontainers PostgreSQL exécute la vraie requête sur le vrai moteur (preuve). Il ne dit rien des performances à volumétrie réelle (limite → `migrations`/`performance`). »
