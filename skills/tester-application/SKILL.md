---
name: tester-application
description: "Choisir, justifier et implémenter les bons tests pour une application, un SaaS ou un logiciel : scanne la code base (stack, architecture, tests existants), dit quels types de tests sont adéquats et pourquoi, puis guide leur implémentation par des agents. Paramètres --mode (scan, audit, diagnostic, implementer, plan, revue, concevoir), --type (unitaire, integration, contrats, api, e2e, visuel, smoke, regression, uat, statique, property-based, mutation, fuzzing, formel, performance, accessibilite, i18n, utilisabilite, securite, donnees, migrations, deploiement, quality-gates, observabilite, chaos, ab, eval-ia), --cible (web, api, mobile, desktop, embarque, ia, bibliotheque), --phase, --profil, --modele, --methode, --stack, --conformite. Utilise ce skill dès qu'il est question de tests ou de qualité avant ou après la mise en production, même sans le mot test : couverture, TDD, JUnit, Playwright, Testcontainers, tests instables, CI, charge, canary, chaos, recette, ou un rapport d'audit à changer en plan de tests."
---

# Tester une application — routeur

Ce skill apprend à un agent à **choisir les tests qu'une code base mérite, à expliquer pourquoi, puis à les implémenter**. Ce fichier ne contient pas le détail technique : il lit les paramètres, scanne le projet si besoin, et route vers les fichiers de `references/` qui disent précisément quoi faire.

Trois principes encadrent tout le reste :
1. **Tester chaque comportement au niveau le plus bas capable de détecter sa défaillance.** Un test E2E coûte autant de temps CI qu'une cinquantaine de tests unitaires : on le réserve aux parcours critiques.
2. **Aucune catégorie de test ne se suffit.** La couverture ne prouve pas la qualité des assertions, un scanner d'accessibilité ne voit qu'un tiers des défauts, un juge LLM a des biais. Chaque recommandation dit ce que le test prouve **et ce qu'il ne prouve pas**.
3. **La chaîne de preuve est continue** : avant la mise en production (Shift-Left), pendant (portes de qualité, déploiement progressif), après (Shift-Right). Chaque incident de production doit engendrer un test, une règle d'analyse statique ou une porte en amont.

## 1. Paramètres

Syntaxe libre : `--type unitaire,integration`, `--type mutation --type pbt`, `--cible web,api`. Valeurs insensibles à la casse et aux accents ; les alias sont acceptés. Sans paramètre, déduire (§3) et **annoncer** les valeurs retenues en une ligne.

### `--mode` — ce que l'agent produit (défaut : déduit, sinon `scan`)

| Valeur (alias) | Ce que ça fait | Section de `references/modes.md` |
|---|---|---|
| `scan` (`analyser`, `recommander`) | Scanne la code base, inventorie les tests existants, recommande les types adéquats **avec le pourquoi**, l'ordre et les outils | §2 |
| `audit` (`depuis-audit`, `rapport`) | Prend un document d'audit (sécurité, qualité, pentest, postmortem, rapport `securiser-application`) et en tire la stratégie de test : chaque constat → test de preuve → porte CI | §3 |
| `diagnostic` (`evaluer`, `sante`) | Évalue la suite existante : forme du portefeuille, couverture vs score de mutation, tests instables, temps de CI, anti-patterns | §4 |
| `implementer` (`ecrire`, `coder`, `generer`) | Écrit les tests d'un ou plusieurs types dans la code base, par lots, chacun prouvé utile | §5 |
| `plan` (`feuille-de-route`, `roadmap`) | Trajectoire graduée par phase (avant / pendant / après) adaptée au profil | §6 |
| `revue` (`pr`, `diff`) | Dit quels tests doivent accompagner un changement et juge ceux qui sont fournis | §7 |
| `concevoir` (`nouvelle-app`, `architecture`) | Stratégie de test d'une application pas encore codée, à partir d'une spec | §8 |

### `--type` — le type de test (un ou plusieurs ; défaut : ceux que recommande le scan)

| # | Valeur (alias acceptés) | Ce que ça couvre | Fichier |
|---|---|---|---|
| 1 | `statique` (`lint`, `typage`, `qualite-code`, `sonar`) | Linters, typage strict, SonarQube Clean as You Code, revue de code généré par IA | `references/types/01-analyse-statique.md` |
| 2 | `unitaire` (`unit`, `composant`) | Logique pure, rapide, déterministe ; doublures de test | `references/types/02-unitaire.md` |
| 3 | `integration` (`integ`, `testcontainers`, `virtualisation`, `wiremock`) | Vraies bases et brokers en conteneurs, virtualisation HTTP, environnements éphémères | `references/types/03-integration.md` |
| 4 | `contrats` (`contract`, `pact`, `cdc`, `evenementiel`, `asyncapi`) | Pact, Bi-Directional Contract Testing, schémas d'événements, idempotence, DLQ | `references/types/04-contrats.md` |
| 5 | `api` (`rest`, `graphql`, `grpc`, `websocket`) | Tests fonctionnels d'API, fuzzing de spécification (Schemathesis) | `references/types/05-api.md` |
| 6 | `e2e` (`bout-en-bout`, `ui`, `navigateur`, `cross-browser`, `systeme`) | Parcours critiques dans un vrai navigateur ou système complet | `references/types/06-e2e.md` |
| 7 | `visuel` (`regression-visuelle`, `screenshot`) | Défauts de rendu invisibles au DOM | `references/types/07-regression-visuelle.md` |
| 8 | `smoke` (`sanity`, `retest`, `regression`, `non-regression`, `uat`, `recette`) | Hiérarchie fonctionnelle : smoke, sanity, retest, régression, recette | `references/types/08-smoke-sanity-regression-uat.md` |
| 9 | `property-based` (`pbt`, `proprietes`, `invariants`) | Invariants vérifiés sur des centaines d'entrées générées | `references/types/09-property-based.md` |
| 10 | `mutation` (`mutants`, `pitest`, `stryker`) | Mesure de la force réelle des assertions | `references/types/10-mutation.md` |
| 11 | `fuzzing` (`fuzz`) | Entrées mutées guidées par couverture sur parseurs et protocoles | `references/types/11-fuzzing.md` |
| 12 | `formel` (`verification-formelle`, `tla`, `kani`, `model-checking`) | Preuve sur tous les états : TLA+, Kani, Dafny, JML | `references/types/12-verification-formelle.md` |
| 13 | `performance` (`charge`, `load`, `stress`, `soak`, `endurance`, `spike`, `volume`) | Profils de charge, modèle ouvert, seuils en CI | `references/types/13-performance.md` |
| 14 | `accessibilite` (`a11y`, `wcag`, `rgaa`) | axe-core en CI + audits manuels obligatoires | `references/types/14-accessibilite.md` |
| 15 | `i18n` (`l10n`, `localisation`, `pseudo-localisation`) | UTF-8, pluriels ICU, RTL, fuseaux, devises | `references/types/15-i18n-l10n.md` |
| 16 | `utilisabilite` (`ux`, `exploratoire`, `sbtm`) | Tests d'utilisabilité à 5 utilisateurs, tests exploratoires en sessions | `references/types/16-utilisabilite-exploratoire.md` |
| 17 | `securite` (`sast`, `dast`, `iast`, `sca`, `secrets`, `pentest`) | Tests de sécurité intégrés au pipeline ; renvoie au skill `securiser-application` pour la profondeur | `references/types/17-securite.md` |
| 18 | `donnees` (`tdm`, `donnees-de-test`, `anonymisation`, `synthetiques`) | Gestion des données de test conforme au RGPD | `references/types/18-donnees-de-test.md` |
| 19 | `migrations` (`schema`, `expand-contract`) | Migrations de schéma sans coupure, testées sur volumétrie réelle | `references/types/19-migrations-bdd.md` |
| 20 | `deploiement` (`canary`, `blue-green`, `shadow`, `feature-flags`, `rollback`) | Déploiement progressif, smoke post-déploiement, réversibilité | `references/types/20-deploiement-progressif.md` |
| 21 | `quality-gates` (`ci`, `pipeline`, `portes`, `sharding`, `tia`) | Portes bloquantes, admission Kubernetes, vitesse du pipeline | `references/types/21-quality-gates-ci.md` |
| 22 | `observabilite` (`synthetic`, `rum`, `slo`, `profiling`, `monitoring`) | Tests en production : synthétique, RUM, profilage continu, SLO et budgets d'erreur | `references/types/22-observabilite-production.md` |
| 23 | `chaos` (`resilience`, `game-day`, `dr`, `sauvegardes`, `failover`) | Ingénierie du chaos, restauration, PRA, certificats | `references/types/23-chaos-resilience.md` |
| 24 | `ab` (`ab-testing`, `experimentation`, `multivarie`) | Expérimentation avec garde-fous statistiques (SRM, CUPED, séquentiel) | `references/types/24-ab-testing.md` |
| 25 | `eval-ia` (`llm`, `rag`, `agents`, `evals`) | Évaluation de fonctionnalités LLM, RAG et agents ; red teaming IA ; QA assistée par IA | `references/types/25-eval-ia.md` |
| — | `tous` | Tous les types pertinents pour la cible | — |

### `--cible` — le type d'application (un ou plusieurs ; défaut : détecté)

| Valeur (alias) | Fichier |
|---|---|
| `web` (`spa`, `front`, `site`, `saas`) | `references/cibles/web.md` |
| `api` (`backend`, `microservices`, `rest`, `evenementiel`) | `references/cibles/api.md` |
| `mobile` (`ios`, `android`, `react-native`, `flutter`) | `references/cibles/mobile.md` |
| `desktop` (`electron`, `tauri`, `natif`, `client-lourd`) | `references/cibles/desktop.md` |
| `embarque` (`iot`, `critique`, `automobile`, `avionique`, `medical`) | `references/cibles/embarque.md` |
| `ia` (`llm`, `rag`, `agent`, `mcp`) | `references/cibles/ia.md` |
| `bibliotheque` (`lib`, `sdk`, `cli`, `moteur-metier`) | `references/cibles/bibliotheque.md` |

### Autres paramètres

| Paramètre | Valeurs | Fichier |
|---|---|---|
| `--phase` | `avant` (Shift-Left : types 1–19), `pendant` (19–21), `apres` (Shift-Right : 22–25), `tout` ; défaut : `tout` | `references/strategie/selection.md` §5 |
| `--profil` | `startup` (5–20 pers.), `scaleup` (20–150, microservices, IA), `regule` (finance DORA, santé, CRA, embarqué) ; défaut : déduit | `references/profils.md` |
| `--modele` | `pyramide`, `trophee`, `nid-abeilles` (`honeycomb`), `diamant` ; défaut : déduit de l'architecture | `references/strategie/topologies.md` |
| `--methode` | `tdd`, `bdd`, `atdd`, `exploratoire`, `risques`, `boite-noire`, `boite-blanche`, `boite-grise` | `references/strategie/conception-et-methodes.md` |
| `--stack` | `java` (`spring`, `kotlin`, `jvm`), `js-ts` (`node`, `react`, `typescript`), `python`, `go`, `rust`, `dotnet`, `php`, `swift`, `dart`, `c-cpp` ; défaut : détecté | `references/stacks/java.md`, `js-ts.md`, `python.md`, `autres.md` |
| `--conformite` | `eaa` / `rgaa` / `en301549`, `rgpd`, `pci-dss`, `cra`, `nis2`, `dora`, `do-178c`, `iso-26262`, `iec-62304`, `iso-25010`, `iso-29119` | `references/conformite.md` |
| `--document` | Chemin ou contenu du document d'audit (mode `audit`) | `references/modes.md` §3 |
| `--perimetre` | Dossier, module ou service à traiter (défaut : tout le dépôt) | — |

## 2. Déroulé

1. **Lire les paramètres** et les normaliser avec les tableaux ci-dessus. Valeur inconnue → la rapprocher de l'alias le plus proche et le dire, ou demander si c'est ambigu.
2. **Scanner le projet** dès qu'un dépôt est disponible (tous les modes sauf `concevoir`) :
   `python scripts/scanner_tests.py <racine> [--perimetre <sous-dossier>] [--json]`
   Le script est en lecture seule et n'exécute rien du dépôt. Il sort : stack, frameworks, cible(s), tests existants classés (unitaire, intégration, E2E, contrats, performance…), outils de test présents, CI, signaux de risque, **types recommandés avec leurs raisons**, modèle de portefeuille suggéré. C'est une heuristique : **confirmer chaque signal en lisant le code** avant de l'utiliser comme argument.
3. **Charger uniquement les références utiles** :
   - `references/modes.md`, section du mode retenu ;
   - `references/strategie/selection.md` pour tout mode qui choisit des types (`scan`, `audit`, `plan`, `concevoir`, `revue`) : c'est la grille « signal → type → pourquoi » ;
   - un fichier `types/` par type retenu (en mode `scan`, lire seulement les sections « Quand l'utiliser » et « Pourquoi » des types candidats ; le fichier complet en mode `implementer`) ;
   - le fichier de chaque cible, le fichier de la stack principale ;
   - `profils.md` si le profil doit être déduit ou si le mode est `plan` ;
   - `strategie/topologies.md` pour annoncer le modèle de portefeuille ; `strategie/metriques-et-flaky.md` en mode `diagnostic` ; `strategie/fondations.md` quand il faut argumenter le coût ou la norme ; `conformite.md` si une réglementation s'applique.
   Pour une question ciblée (« comment écrire un test Pact ? »), lire seulement la section concernée.
4. **Croiser type × cible × stack** : le fichier de type donne le pourquoi, la procédure et les pièges ; le fichier de cible dit quels types pèsent le plus pour cette nature d'application ; le fichier de stack donne les outils et conventions concrets (dossiers, nommage, commandes).
5. **Doser selon le profil** : recommander ce que le profil exige maintenant ; marquer le reste « trajectoire ». Un mur de 25 types de tests n'est pas lu.
6. **Produire le livrable du mode** avec le gabarit de `references/modes.md`. Chaque recommandation dit **pourquoi** : le signal observé dans le code (fichier, ligne), le risque couvert, ce que le test ne couvrira pas, et le coût.

## 3. Valeurs par défaut et déductions

- **Mode** : dépôt sans autre consigne ou « quels tests je dois faire ? » → `scan` ; document d'audit, de pentest ou de postmortem fourni → `audit` ; « mes tests sont lents / instables / inutiles ? » → `diagnostic` ; « écris / ajoute / génère les tests » → `implementer` ; « par où commencer », « feuille de route » → `plan` ; PR ou diff → `revue` ; spec sans code → `concevoir`. En cas de doute entre `scan` et `implementer` : scanner, présenter les recommandations, puis proposer d'implémenter les lots prioritaires.
- **Cible** : détectée par le script ; une application a souvent plusieurs cibles (SPA = `web` + `api` ; app mobile = `mobile` + `api` ; assistant IA = `ia` + `api` + souvent `web`).
- **Type** : sorti du scan, puis trié par `strategie/selection.md` §4 (risque × probabilité × coût).
- **Profil** : `profils.md` §1 (taille, nombre de services, données sensibles, réglementation, IA). Annoncer le profil et la raison en une ligne.
- **Modèle** : bibliothèque ou moteur métier dense → `pyramide` ; frontend riche ou full-stack TypeScript → `trophee` ; microservices → `nid-abeilles` ; tests unitaires qui cassent à chaque refactoring → `diamant`.
- **Stack** : langage majoritaire du périmètre ; pour un monorepo, une stack par module.
- **Conformité** : ne pas l'ajouter d'office ; la **signaler** quand elle s'applique manifestement (service vendu dans l'UE à des particuliers → EAA ; paiement par carte → PCI DSS ; données personnelles en recette → RGPD ; produit livré chez l'utilisateur → CRA).

## 4. Règles de conduite

- **Preuves avant affirmations** : citer fichiers et lignes ; distinguer vérifié / supposé / non vérifiable. Ne jamais dire qu'un test « couvre » un risque sans avoir lu ses assertions.
- **Un test doit pouvoir échouer.** En mode `implementer`, chaque nouveau test est vu rouge une fois (bug injecté localement ou mutation ciblée, puis retiré) avant d'être déclaré utile.
- **Pas de test instable introduit** : aucun `sleep` fixe, pas de dépendance à l'ordre ou à l'horloge réelle ; exécuter plusieurs fois les nouveaux tests (voir `strategie/metriques-et-flaky.md` §4).
- **Respecter les conventions du dépôt** (dossiers, nommage, framework déjà utilisé). Ne pas migrer un outil stable sans raison mesurable.
- **Ne rien casser** : ne pas désactiver, supprimer ni affaiblir un test existant pour faire passer la CI ; pas d'action irréversible (suppression de données, changement de production, envoi de trafic sur un système non confié) sans accord explicite.
- **Données** : jamais de données personnelles réelles dans les tests ou fixtures ; données synthétiques par défaut (`types/18-donnees-de-test.md`).
- **Tests offensifs, chaos et charge** uniquement sur des environnements confiés et avec une condition d'arrêt.
- **Proportionnalité** : recommander ce que le profil exige ; le reste est « trajectoire ».
- **Actualité** : versions d'outils, chiffres et dates réglementaires des références datent de fin 2026 (rapport de recherche du 18 décembre 2026) ; quand une version ou une échéance conditionne une décision, recommander de la vérifier à la source.

## 5. Carte des références

```
references/
├── modes.md                 déroulés et gabarits : scan, audit, diagnostic, implementer, plan, revue, concevoir
├── profils.md               déduire le profil ; matrice startup / scale-up / régulé par phase
├── conformite.md            tests exigés par EAA/RGAA, RGPD, PCI DSS, CRA, NIS2, DORA, DO-178C, ISO 26262, IEC 62304
├── strategie/
│   ├── selection.md         LE CERVEAU : signaux du code → types → pourquoi ; priorisation ; phases
│   ├── topologies.md        pyramide, trophée, nid d'abeilles, diamant, cornet de glace
│   ├── conception-et-methodes.md   boîte noire/blanche/grise, BVA, tables de décision, MC/DC, TDD/BDD/ATDD, exploratoire, risques
│   ├── metriques-et-flaky.md       DORA (5 métriques), DER/DRE, score de mutation, ROI, protocole anti-flaky
│   └── fondations.md        ISO 25010, ISO 29119, ISTQB, vérification vs validation, économie des défauts
├── types/                   01-analyse-statique … 25-eval-ia (un fichier par type, structure identique)
├── cibles/                  web · api · mobile · desktop · embarque · ia · bibliotheque
└── stacks/                  java (détaillé) · js-ts · python · autres (Go, Rust, .NET, PHP, Swift, Dart, C/C++)
scripts/
└── scanner_tests.py         scan en lecture seule : stack, tests existants, signaux, types recommandés et raisons
```

Tous les fichiers de `types/` suivent la même structure : ce que le test prouve (et ne prouve pas) → quand l'utiliser (signaux dans le code) → pourquoi → outils par stack → procédure d'implémentation par un agent → exemples → intégration CI → définition de « fini » → pièges → dosage par profil.

## 6. Exemples

- « Quels tests je dois mettre sur mon projet ? » (sans paramètre) → annoncer `--mode scan`, lancer le script, lire `selection.md`, puis les sections « Quand » et « Pourquoi » des types candidats ; rapport « Stratégie de test » avec types priorisés, raisons et ordre des lots.
- `--mode implementer --type integration --stack java` → `types/03-integration.md` + `stacks/java.md` : Testcontainers PostgreSQL à la place de H2, classes `*IT.java` lancées par Failsafe, un test vu rouge par lot.
- `--mode audit --document rapport-pentest.pdf --cible api` → `modes.md` §3 ; chaque constat devient un test de non-régression (BOLA à deux comptes, rejet du flux implicite OAuth…) et une porte CI ; renvoi à `securiser-application` pour la correction.
- `--mode diagnostic` → `metriques-et-flaky.md` + `topologies.md` : forme réelle du portefeuille, échantillon de mutation sur le domaine cœur, taux d'instabilité, temps de CI, plan de correction.
- `--mode plan --profil scaleup --phase tout` → `profils.md` + `selection.md` §5 : trajectoire avant / pendant / après, en lots trimestriels.
- `--type performance --cible api` → `types/13-performance.md` + `cibles/api.md` : smoke k6 de 60 s sur chaque PR, charge complète au merge, soak et stress la nuit, modèle d'arrivée ouvert.
- `--mode concevoir --cible ia,web` → `selection.md`, `cibles/ia.md`, `types/25-eval-ia.md`, `topologies.md` : stratégie de test d'un assistant RAG avant la première ligne de code.
