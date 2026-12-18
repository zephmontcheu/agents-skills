# Topologies de portefeuille de tests (`--modele`)

> La forme du portefeuille dit **où** se trouve la majorité de l'effort de test. Le principe commun à tous les modèles : tester chaque comportement au niveau le plus bas capable de détecter la défaillance. Le modèle se choisit d'après l'architecture, pas par goût.

## Sommaire
1. Les cinq formes
2. Choisir le modèle à partir du code
3. Mesurer la forme actuelle
4. Corriger un cornet de glace
5. Ordres de grandeur de coût

---

## 1. Les cinq formes

| Modèle | Couche dominante | Architectures cibles | Forces | Risques |
|---|---|---|---|---|
| **Pyramide** (Mike Cohn) | Unitaire (~70 %), services/intégration (~20 %), E2E (~10 %) | Bibliothèques, moteurs métier denses, monolithes modulaires | Feedback en minutes, localisation précise, CI bon marché | Sur-mock (vert isolément, cassé ensemble) ; friction aux refactorings si les tests collent à l'implémentation |
| **Testing Trophy** (Kent C. Dodds) | Intégration, sur un socle d'analyse statique | Front riche et full-stack modernes (React, TypeScript) | Meilleur ratio confiance/coût ; le typage et le lint suppriment les tests triviaux | Sous-couvrir les algorithmes complexes au niveau unitaire |
| **Nid d'abeilles** (Honeycomb) | Intégration/composants orientés API | Microservices | Le risque est dans les interactions entre services | Dépend de la maîtrise des dépendances (Testcontainers, mocks HTTP, contrats) pour rester rapide |
| **Diamant** | Intégration (base unitaire réduite, sommet E2E fin) | Systèmes où les unitaires cassent à chaque refactoring | Résiste aux refactorings internes ; flux transverses réalistes | Diagnostic de cause racine moins fin |
| **Cornet de glace** (anti-modèle, aussi « cupcake ») | Tests manuels et E2E UI massifs | Aucune (dérive organisationnelle) | Illusion de couverture de bout en bout | Pipelines lents, instabilité chronique, dette de maintenance, détection tardive |

## 2. Choisir le modèle à partir du code

| Ce que montre le scan | Modèle |
|---|---|
| Bibliothèque, SDK, moteur de calcul, règles métier denses, peu d'I/O | `pyramide` |
| Application React/Vue/Svelte + API dans le même dépôt, TypeScript strict | `trophee` |
| Plusieurs services déployés séparément, communication HTTP/gRPC/événements | `nid-abeilles` (+ contrats entre services) |
| Monolithe en refactoring permanent, tests unitaires très mockés qui cassent souvent | `diamant` |
| Application mobile | pyramide côté logique + quelques parcours natifs sur appareils réels |
| Embarqué critique | pyramide stricte + SIL/PIL/HIL (voir `cibles/embarque.md`) |

Un monorepo peut avoir plusieurs modèles : un par module. Annoncer le modèle retenu et la raison en une ligne.

## 3. Mesurer la forme actuelle

1. Compter les tests par niveau (le script le fait par heuristique de nommage et de dossiers ; vérifier un échantillon).
2. Mesurer le **temps** par niveau : la forme en temps est souvent plus parlante que la forme en nombre (50 E2E peuvent prendre 90 % du temps de CI).
3. Comparer au modèle visé et le dire : « 640 tests dont 310 E2E Cypress (48 %) qui prennent 22 des 25 minutes de CI : cornet de glace ; visé : trophée ».

## 4. Corriger un cornet de glace

1. Lister les E2E et, pour chacun, la règle qu'il vérifie vraiment.
2. Descendre chaque règle au niveau le plus bas qui la détecte (validation → unitaire ; persistance → intégration ; accord entre services → contrat).
3. Ne garder en E2E que les parcours critiques (5 à 10 pour une startup) : inscription/connexion, achat/paiement, action cœur du produit.
4. Supprimer un E2E seulement quand ses vérifications existent plus bas **et** sont vues rouges une fois.
5. Mesurer à nouveau temps de CI et taux d'instabilité.

## 5. Ordres de grandeur de coût

- Un test Playwright de 3 s consomme autant de temps CI qu'environ 50 tests unitaires Vitest.
- Vitest est donné 2 à 4 fois plus rapide que Jest sur des suites TypeScript (mode watch < 200 ms contre 3 à 5 s sur 500 tests, selon des bancs d'essai d'éditeurs) ; ne migrer que si la lenteur gêne réellement.
- Le démarrage d'un conteneur Testcontainers coûte quelques secondes : partager le conteneur entre classes de test (singleton) et utiliser `tmpfs` pour les bases.
