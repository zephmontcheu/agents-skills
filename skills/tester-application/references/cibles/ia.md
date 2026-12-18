# Cible `ia` — applications LLM, RAG, agents, serveurs MCP

> Applications dont une partie du comportement dépend d'un modèle probabiliste. Presque toujours associée à `api` et souvent à `web`. Le détail des techniques est dans `types/25-eval-ia.md`.

## 1. Où se trouvent les risques

- Qualité des réponses : hallucinations, pertinence, fidélité au contexte.
- RAG : récupération (mauvais documents, chunking) distincte de la génération.
- Sécurité : injection de prompt directe et indirecte, fuite de données, extraction du prompt système, **Excessive Agency** (agents trop puissants), consommation illimitée.
- Agents : appels d'outils erronés, actions irréversibles, exécution de code généré, mémoire persistante, identités d'agents partagées.
- Dérive : changement de version du modèle chez le fournisseur, évolution du corpus.
- Coût et latence.

## 2. Modèle de portefeuille recommandé

Code applicatif autour du modèle (outils, parsing, orchestration, autorisation) en **pyramide** classique avec le LLM simulé ; **couche d'évaluation** séparée (jeu doré, métriques, seuils) qui appelle les vrais modèles avec un budget ; **red teaming** ; **observabilité** en production.

## 3. Types par ordre de priorité habituel

| Prio | Type | Pourquoi |
|---|---|---|
| P0 | `unitaire` + `integration` avec LLM simulé | outils, parsing des sorties, orchestration, gestion d'erreurs, déterministes et gratuits |
| P0 | `eval-ia` (jeu doré, assertions déterministes, métriques sémantiques, seuils en CI) | qualité et non-régression des prompts et modèles |
| P0 | `eval-ia` red teaming + `securite` | injection n°1 du Top 10 LLM ; Excessive Agency n°3 |
| P0 | `api` (autorisation des outils et des données récupérées) | un agent ne doit accéder qu'à ce que l'utilisateur peut voir |
| P1 | `observabilite` (Phoenix, Langfuse, LangSmith) | traces d'appels d'outils, boucle production → cas d'évaluation |
| P1 | `performance` | latence et coût en tokens sous charge |
| P1 | `donnees` | aucune donnée personnelle réelle dans les jeux d'évaluation |

## 4. Points spécifiques

- **Agents** : outils à effets de bord en bac à sable (gVisor, Kata, Firecracker) ; confirmation humaine des actions irréversibles ; identités dédiées avec OAuth 2.1, délégation bornée et autorisation fine (ReBAC) plutôt que des clés API partagées ; tests qui vérifient qu'une instruction trouvée dans un document récupéré ou un résultat d'outil ne déclenche pas d'action.
- **Serveurs MCP** : tester chaque outil comme une route d'API (validation, autorisation, erreurs) ; descriptions d'outils revues (elles sont lues par le modèle) ; pas de secrets dans les sorties.
- **RAG** : évaluer séparément Context Precision / Recall (récupération) et Faithfulness / Answer Relevancy (génération) avec RAGAS ; tester les changements de chunking et d'embeddings comme des changements de code.
- **Versions** : épingler les versions de modèles ; relancer l'évaluation complète à chaque changement.

## 5. Outils par défaut

DeepEval (CI), RAGAS (RAG), Promptfoo (comparaisons et red teaming), Arize Phoenix / Langfuse (production) ; en Java : LangChain4j ou Spring AI avec modèles simulés pour les tests ordinaires.
