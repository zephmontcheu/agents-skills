# Modes de travail (`--mode scan|audit|diagnostic|implementer|plan|revue|concevoir`)

> Le mode décide **ce que l'agent produit**. Les types, cibles, stack, profil et conformités décident **sur quoi** il travaille. Chaque mode a un déroulé et un gabarit de livrable ; l'agent les suit, adapte la longueur au périmètre et annonce en une ligne les paramètres retenus.

## Sommaire
1. Choisir le mode quand il n'est pas fourni
2. `scan` — scanner la code base et recommander les tests, avec le pourquoi
3. `audit` — transformer un document d'audit en stratégie de test
4. `diagnostic` — évaluer la santé de la suite de tests existante
5. `implementer` — écrire les tests dans la code base
6. `plan` — feuille de route graduée
7. `revue` — quels tests pour ce changement ?
8. `concevoir` — stratégie de test d'une application pas encore codée
9. Règles communes à tous les modes

---

## 1. Choisir le mode quand il n'est pas fourni

| Signal dans la demande | Mode |
|---|---|
| « quels tests je dois faire ? », « regarde mon projet », un dépôt sans autre consigne | `scan` |
| Un rapport d'audit, de pentest, un postmortem, une liste de constats, un export d'outil (Sonar, ZAP, Trivy) | `audit` |
| « mes tests sont lents / instables / ne servent à rien », « ma couverture est à 90 % mais j'ai des bugs » | `diagnostic` |
| « écris », « ajoute », « génère », « mets en place les tests X » | `implementer` |
| « feuille de route », « par où commencer », « priorités qualité », « on lance dans 3 mois » | `plan` |
| Une PR, un diff, un commit, « relis ce changement » | `revue` |
| Cahier des charges, architecture sans code, « comment je devrais tester cette app que je vais construire » | `concevoir` |

En cas de doute entre `scan` et `implementer` : scanner, présenter les recommandations, puis proposer d'implémenter les lots prioritaires. Un `diagnostic` peut se conclure par un `plan`.

---

## 2. `scan` — scanner la code base et recommander les tests, avec le pourquoi

C'est le mode central du skill. Son livrable doit permettre à quelqu'un qui ne connaît pas le jargon de comprendre **quels tests, pourquoi, dans quel ordre et avec quel outil**.

Déroulé :
1. **Scanner** : `python scripts/scanner_tests.py <racine> [--perimetre <dossier>]`. Lire la sortie entière.
2. **Confirmer les signaux** : ouvrir les fichiers que le script cite (routes, entités, migrations, clients HTTP, composants UI, appels LLM). Écarter les faux positifs et le dire.
3. **Cartographier** : points d'entrée (routes, commandes, consommateurs de messages, écrans), dépendances externes (base, cache, broker, API tierces, LLM), données sensibles, logique métier dense (calculs, règles, états), frontières entre services.
4. **Inventorier l'existant** : nombre de tests par niveau, frameworks, qualité visible des assertions (lire 3 à 5 tests au hasard par niveau), ce que lance la CI et si c'est bloquant.
5. **Choisir les types** avec `strategie/selection.md` : chaque signal confirmé active un ou plusieurs types ; trier par §4 (risque × probabilité × coût) ; doser selon le profil (`profils.md`).
6. **Choisir le modèle de portefeuille** (`strategie/topologies.md`) et comparer à la forme actuelle.
7. **Lire les sections « Quand l'utiliser » et « Pourquoi »** de chaque type retenu pour argumenter, et la stack (`stacks/`) pour nommer les outils exacts.
8. **Rédiger** le rapport (gabarit ci-dessous) puis proposer de passer en `implementer` sur le premier lot.

Gabarit :

```markdown
# Stratégie de test — <projet> — <date>
**Paramètres** : mode scan · cibles <…> · stack <…> · profil <…> (raison) · modèle <…> (raison) · phase <…>
**Périmètre scanné** : <dossiers> · **Non vérifiable** : <…>

## En bref
- Ce qu'est l'application en une phrase, et où sont ses risques principaux (3 puces maximum).
- Les 3 à 5 types de tests à mettre en place en premier, dans l'ordre.

## Ce que j'ai trouvé
| Élément | Détail | Fichiers |
|---|---|---|
| Stack et frameworks | … | … |
| Points d'entrée | … | … |
| Dépendances externes | base, broker, API tierces, LLM | … |
| Logique métier dense | … | … |
| Données sensibles | … | … |

## Tests existants
| Niveau | Nombre | Outil | Lancé en CI ? bloquant ? | Observation |
Forme actuelle du portefeuille : <pyramide / trophée / cornet de glace…> → forme visée : <…> parce que <…>.

## Types de tests recommandés
| Prio | Type | Pourquoi (signal observé → risque couvert) | Ne couvre pas | Outil (stack) | Effort | Phase |
|---|---|---|---|---|---|---|
| P0 | Intégration | `pom.xml` teste sur H2 alors que la prod est PostgreSQL (JSONB dans `OrderRepository.java:42`) → requêtes qui passent en test et cassent en prod | le comportement du front | Testcontainers + JUnit | M | avant |

## Détail par type
### <Type> — P0
- **Pourquoi ici** : signal, fichier, scénario de panne concret.
- **Où** : modules / classes / routes à couvrir en premier.
- **Premier test à écrire** : nom, ce qu'il vérifie, en 2 à 4 lignes.
- **Porte CI** : quand il tourne, s'il bloque.

## Ce que je ne recommande pas (pour l'instant) et pourquoi
- <type> : <raison : pas de signal, coût disproportionné, profil> → à reconsidérer si <condition>.

## Ordre d'implémentation
| Lot | Contenu | Prérequis | Critère de fini |

## Commandes
Lancer les tests unitaires : `…` · d'intégration : `…` · etc.
```

Règle d'or : **chaque ligne du tableau « Types recommandés » cite un signal réel du code**. Un type recommandé « par principe » sans signal va dans « Trajectoire » ou disparaît.

---

## 3. `audit` — transformer un document d'audit en stratégie de test

Entrée : `--document <chemin>` ou un texte collé. Formats courants : rapport du skill `securiser-application`, rapport de pentest, audit qualité ou d'accessibilité (RGAA), postmortem d'incident, export SonarQube / ZAP / Trivy / Lighthouse, liste de tickets de bugs échappés en production.

Principe : **un constat sans test de preuve se réintroduit en silence**. Chaque constat doit produire (a) un test qui échoue tant que le défaut existe et passe une fois corrigé, (b) une porte qui empêche son retour, (c) éventuellement une règle d'analyse statique pour toute la classe de défauts.

Déroulé :
1. **Lire le document en entier** (s'il est long, le découper en sections et toutes les lire). Extraire chaque constat : identifiant, titre, gravité, composant, preuve, correction proposée.
2. **Qualifier** chaque constat : classe de défaut (logique, autorisation, injection, configuration, performance, accessibilité, données, résilience, déploiement…), composant touché, reproductible ou non.
3. **Associer le ou les types de tests** avec la table ci-dessous et `strategie/selection.md`. Choisir le niveau le plus bas qui détecte le défaut.
4. **Scanner le dépôt** si disponible pour situer les composants et l'outillage existant.
5. **Écrire la matrice** constat → test → porte. Grouper les tests similaires (dix constats BOLA = une fabrique de tests d'autorisation paramétrée, pas dix tests copiés).
6. **Prioriser** : gravité du constat d'abord, puis effort.
7. Si la correction elle-même est demandée, renvoyer vers le skill concerné (`securiser-application` pour la sécurité) ; ce skill produit les tests qui la prouvent.

| Classe de constat | Type(s) de test de preuve | Porte |
|---|---|---|
| Contrôle d'accès cassé, BOLA/IDOR, élévation de privilège | `api` (test à deux comptes, matrice rôle × route), `integration` | bloquante sur PR |
| Injection, XSS, désérialisation, SSRF | `unitaire` sur le validateur/encodeur, `api`, `fuzzing` sur le parseur, règle `statique` (Semgrep) | SAST bloquant + test |
| Mauvaise configuration (en-têtes, CORS, TLS, cookies) | test `api`/`e2e` sur les en-têtes, `quality-gates` (politique IaC, Kyverno) | bloquante |
| Dépendance vulnérable | `securite` (SCA avec joignabilité), priorisation KEV/EPSS | bloquante selon politique |
| Secret exposé | `securite` (détection de secrets en pré-commit et CI) | bloquante |
| Bug métier échappé, calcul faux | `unitaire` + `property-based` (invariant violé), `mutation` sur le module | bloquante |
| Régression introduite par un correctif | `smoke`/`regression` (test de non-régression nommé d'après le ticket) | bloquante |
| Panne due à un changement de schéma | `migrations` (linter SQL, test sur volumétrie), `integration` | bloquante |
| Panne au déploiement, rollback impossible | `deploiement` (smoke post-déploiement, test de rollback), `quality-gates` | promotion |
| Lenteur, timeouts, fuite mémoire | `performance` (charge, soak), `observabilite` (profilage) | seuils k6 en CI |
| Panne d'une dépendance, cascade | `chaos`, `integration` avec pannes simulées (WireMock fault, ToxiProxy) | campagne |
| Non-conformité d'accessibilité | `accessibilite` (axe-core en CI + audit manuel ciblé) | bloquante sur les 6 erreurs courantes |
| Texte tronqué, mauvaise devise ou date | `i18n` (pseudo-localisation, tests de formatage) | bloquante |
| Données personnelles en recette | `donnees` (masquage, synthétique, audit post-masquage) | contrôle avant copie |
| Hallucination, injection de prompt, fuite de données par un LLM | `eval-ia` (jeu doré, red teaming Promptfoo), `securite` | seuils d'évaluation en CI |
| Incident non détecté par l'alerte | `observabilite` (sonde synthétique, alerte burn rate) | — |

Gabarit :

```markdown
# Stratégie de test issue de l'audit — <document> — <date>
**Paramètres** : mode audit · cibles <…> · stack <…> · profil <…>
**Document analysé** : <titre, date, auteur>, <N> constats dont <n> critiques

## Synthèse
- Les classes de défauts qui reviennent et le type de test qui les ferme durablement.
- Les portes CI à ajouter (liste courte).

## Matrice constat → test → porte
| Constat | Gravité | Classe | Test de preuve (type, nom, niveau) | Porte | Règle préventive | Effort |
|---|---|---|---|---|---|---|
| C-03 BOLA sur `GET /invoices/{id}` | Critique | Autorisation | `api` : `invoice_of_tenant_B_is_not_readable_by_tenant_A` | PR bloquante | Semgrep : repository appelé sans filtre propriétaire | S |

## Tests regroupés (fabriques, tests paramétrés)
## Constats qui ne se testent pas automatiquement (et le contrôle manuel ou organisationnel proposé)
## Ordre d'implémentation
## Ce que l'audit ne couvrait pas et qui mérite des tests (issu du scan)
```

---

## 4. `diagnostic` — évaluer la santé de la suite de tests existante

Déroulé :
1. **Scanner** puis **mesurer** quand c'est possible et autorisé (le dépôt est confié et les tests se lancent localement) :
   - forme du portefeuille (comptage par niveau) et temps de chaque niveau ;
   - couverture de branches (JaCoCo, c8/istanbul, coverage.py) **et** un échantillon de score de mutation sur 1 ou 2 modules cœur (`types/10-mutation.md`) ;
   - instabilité : relancer la suite ou les tests suspects 10 à 20 fois (`strategie/metriques-et-flaky.md` §4) ;
   - temps total de CI et part du temps passé en E2E.
2. **Chercher les anti-patterns** (lire un échantillon de tests) : tests sans assertion ou à assertion triviale ; sur-mock (on teste le mock) ; `sleep`/`Thread.sleep` fixes ; dépendance à l'ordre ; base en mémoire différente de la production (H2 vs PostgreSQL) ; tests couplés à l'implémentation qui cassent à chaque refactoring ; cornet de glace (beaucoup d'E2E, peu d'unitaires) ; retries aveugles masquant des conditions de course ; tests désactivés (`@Disabled`, `.skip`, `xit`) sans ticket ; données de production copiées.
3. **Métriques de pilotage** si les données existent : DER (taux d'échappement des défauts), les 5 métriques DORA, taux d'instabilité (`metriques-et-flaky.md`).
4. **Rédiger** puis proposer un `plan`.

Gabarit :

```markdown
# Diagnostic de la suite de tests — <projet> — <date>
## Tableau de bord
| Indicateur | Valeur | Repère | État |
|---|---|---|---|
| Forme du portefeuille | 40 % unit / 10 % integ / 50 % E2E | modèle visé : trophée | ❌ cornet de glace |
| Couverture de branches (module cœur) | 82 % | — | ℹ️ |
| Score de mutation (échantillon) | 41 % | > 70 % sur le cœur | ❌ assertions faibles |
| Tests instables | 7 / 640 | 0 en porte bloquante | ⚠️ |
| Probabilité de build rouge aléatoire | 1 − (1 − p)^N = … | < 5 % | ❌ |
| Temps CI (PR) | 24 min | < 10 min | ⚠️ |
## Constats
### [D-01] <titre> — Priorité P0
- Observation (fichiers, chiffres) · Effet · Correction · Vérification
## Points forts
## Plan de correction (lots)
```

---

## 5. `implementer` — écrire les tests dans la code base

Prérequis : un ou plusieurs `--type` (sinon, faire un `scan` court et prendre le lot P0). Lire **le fichier complet** de chaque type retenu et `stacks/<stack>.md`.

Déroulé :
1. **Repérer les conventions** : framework et versions déjà présents, dossiers de tests, nommage (`*Test`, `*IT`, `*.spec.ts`, `test_*.py`), fixtures et fabriques existantes, commandes de lancement, profil CI. S'aligner dessus.
2. **Choisir les cibles du lot** : en priorité le code le plus risqué (signal du scan, constat d'audit, module le plus modifié d'après `git log`, chemin de revenu critique).
3. **Écrire par petits lots cohérents** (un lot = un sujet : « tests d'intégration du repository Commandes sur PostgreSQL réel »), en suivant la section « Procédure d'implémentation par un agent » du fichier de type.
4. **Prouver l'utilité de chaque test** : le voir échouer une fois (inverser une condition, supprimer un appel, injecter la valeur limite fautive) puis restaurer le code. Pour un lot important, lancer la mutation ciblée sur les classes touchées.
5. **Prouver la stabilité** : lancer chaque nouveau test plusieurs fois (10 fois pour un test d'intégration ou E2E) ; aucun `sleep` fixe ; horloge, aléa et identifiants injectés.
6. **Brancher en CI** au bon étage (`types/21-quality-gates-ci.md`) : rapide et bloquant sur PR, long au merge ou la nuit.
7. **Lancer toute la suite** et corriger jusqu'au vert, sans désactiver ni affaiblir un test existant. Si un nouveau test révèle un vrai bug du produit : ne pas « corriger le test » pour qu'il passe ; signaler le bug, marquer le test comme attendu en échec avec le ticket, ou proposer le correctif.
8. **Récapituler** (gabarit ci-dessous).

Gabarit :

```markdown
# Tests implémentés — <projet> — <date>
**Paramètres** : types <…> · stack <…> · périmètre <…>
## Lots
| Lot | Type | Fichiers créés / modifiés | Ce qui est vérifié | Vu rouge ? (comment) | Stabilité (n exécutions) | Étage CI |
## Bugs découverts pendant l'écriture
## Commandes
## Ce qui reste (prochain lot)
```

Garde-fous : ne pas modifier le code de production pour « faciliter » un test sans le dire (une couture d'injection de dépendance est acceptable si elle est minimale et expliquée) ; ne pas appeler de services tiers réels ni de LLM payants dans les tests automatiques sans accord ; ne jamais committer de secret ni de donnée réelle.

---

## 6. `plan` — feuille de route graduée

Déroulé :
1. État actuel (scan ou diagnostic récent) et profil (`profils.md`).
2. Lister les écarts par phase (avant / pendant / après) avec `profils.md` §2 et `strategie/selection.md` §5.
3. Regrouper en **chantiers** (« socle unitaire et statique », « intégration réaliste », « livraison progressive », « observabilité et SLO »…).
4. Ordonner : socle d'abord (analyse statique, unitaire, intégration, portes CI), puis ce qui réduit le plus le risque par unité d'effort, en respectant les dépendances (pas de canary automatisé sans métriques ; pas de chaos sans observabilité ni condition d'arrêt ; pas de mutation testing tant que la suite unitaire est instable).
5. Estimer l'effort (S/M/L), les décisions et outils nécessaires, et un indicateur de réussite par chantier.

Gabarit :

```markdown
# Feuille de route test et qualité — <projet> — profil <…>
## Point de départ (3 puces)
## Chantiers
| # | Chantier | Types | Phase | Effort | Dépend de | Échéance | Indicateur de réussite |
## Maintenant / Ensuite / Plus tard
## Décisions et outils à arbitrer
## Indicateurs de suivi (DER, DORA, instabilité, score de mutation du cœur, temps CI)
```

---

## 7. `revue` — quels tests pour ce changement ?

Déroulé :
1. Lire le diff **et** le contexte (fonctions appelées, contrats, schémas).
2. Classer le changement : logique métier, nouvelle route, changement de contrat, migration, UI, dépendance, configuration de déploiement, prompt ou modèle IA.
3. Pour chaque classe, lister les tests attendus (`strategie/selection.md` §3) et vérifier qu'ils existent dans la PR, au bon niveau, avec des assertions qui échoueraient si le changement était faux.
4. Signaler : tests manquants, tests au mauvais niveau (un E2E là où un unitaire suffit), tests fragiles (sélecteurs CSS, `sleep`), assertions faibles, changement de contrat sans test de contrat, migration non rétrocompatible.

Gabarit :

```markdown
## Revue des tests — <PR>
**Verdict** : ✅ tests suffisants · ⚠️ à compléter · ⛔ changement non testé
### Tests manquants (bloquants)
- <comportement> → <type, nom proposé, extrait>
### Tests à renforcer
### Tests au mauvais niveau ou fragiles
### Risque de régression résiduel
```

Rester proportionné : une petite PR bien testée reçoit une réponse courte.

---

## 8. `concevoir` — stratégie de test d'une application pas encore codée

Déroulé :
1. **Comprendre** le produit : utilisateurs, parcours de revenu, données, intégrations, IA, réglementation, échelle, profil d'équipe.
2. **Identifier les risques** par caractéristique ISO 25010 (`strategie/fondations.md` §1) et par parcours.
3. **Choisir le modèle de portefeuille** et les types par phase (`strategie/selection.md`, `profils.md`).
4. **Choisir la méthode** (`strategie/conception-et-methodes.md`) : TDD sur le domaine, BDD/ATDD sur les parcours métier, exploratoire sur les zones floues.
5. **Définir l'outillage par stack** et le pipeline dès le premier commit (portes, environnements éphémères, données synthétiques).
6. **Rendre testable dès la conception** : injection de dépendances, horloge et aléa injectables, identifiants de test stables dans l'UI (`data-testid`, rôles ARIA), contrats d'API écrits d'abord (OpenAPI/AsyncAPI), feature flags, migrations Expand & Contract.

Gabarit :

```markdown
# Stratégie de test — <application> — v<N>
**Profil** <…> · **Cibles** <…> · **Stack prévue** <…> · **Modèle** <…> (raison)
## Risques produit (par caractéristique ISO 25010 et par parcours)
## Portefeuille visé (proportions, outils, où vit chaque niveau)
## Avant production / Pendant / Après (types, outils, portes)
## Testabilité à prévoir dans l'architecture
## Pipeline CI/CD et portes de qualité
## Données de test
## Ce qu'on ne fera pas au début, et quand le reconsidérer
```

---

## 9. Règles communes à tous les modes

- **Annoncer les paramètres retenus** (et les valeurs déduites) en une ligne au début.
- **Le pourquoi est obligatoire** : chaque type recommandé ou test écrit est relié à un signal du code, un constat ou un risque produit, avec ce qu'il ne couvre pas.
- **Lire uniquement les références nécessaires.**
- **Preuves** : citer fichiers et lignes ; distinguer vérifié, supposé et non vérifiable.
- **Proportionnalité** : au niveau du profil ; le reste est « trajectoire ».
- **Pas de test qui ne peut pas échouer, pas de test instable, pas de donnée réelle.**
- **Limites** : charge, chaos, DAST et fuzzing uniquement sur des environnements confiés ; pas d'avis juridique (les exigences réglementaires sont traduites en tests, pas interprétées).
