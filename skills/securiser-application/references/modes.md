# Modes de travail (`--mode audit|durcir|concevoir|revue|plan`)

> Le mode décide **ce que l'agent produit**. Les axes, cibles, palier, conformités et référentiels décident **sur quoi** il travaille. Chaque mode a un déroulé et un gabarit de livrable ; l'agent les suit, adapte la longueur au périmètre, et annonce en une ligne les paramètres retenus.

## Sommaire
1. Choisir le mode quand il n'est pas fourni
2. `audit` — évaluer l'existant et produire un rapport priorisé
3. `durcir` — appliquer les corrections dans le code et la configuration
4. `concevoir` — sécuriser une application dès la conception
5. `revue` — revue de sécurité d'un changement (PR, diff)
6. `plan` — feuille de route vers un palier
7. Règles communes à tous les modes

---

## 1. Choisir le mode quand il n'est pas fourni

| Signal dans la demande | Mode |
|---|---|
| « audite », « évalue », « est-ce sécurisé ? », « fais l'état des lieux », un dépôt sans demande de modification | `audit` |
| « sécurise », « corrige », « durcis », « mets en place », « ajoute la CSP / le MFA… » sur un code existant | `durcir` |
| Nouvelle application, cahier des charges, architecture sans code, « comment devrais-je construire… » | `concevoir` |
| Une PR, un diff, un commit, « relis ce changement » | `revue` |
| « feuille de route », « par où commencer », « plan pour atteindre… », « priorités sécurité » | `plan` |

En cas de doute entre `audit` et `durcir` : faire l'`audit` d'abord, puis proposer de passer en `durcir` sur les constats prioritaires.

## 2. `audit` — évaluer l'existant et produire un rapport priorisé

Déroulé :
1. **Cadrer** : lancer `python scripts/detecter_contexte.py <racine>` pour repérer cibles, langages, frameworks, infrastructure, signaux IA. Fixer cibles, axes (défaut : les 7), palier (déduit, `paliers.md` §1), conformités applicables.
2. **Cartographier** : points d'entrée (routes, API, commandes, files, webhooks), frontières de confiance, données sensibles, dépendances, pipeline CI/CD, infrastructure. Un DFD rapide (`methodes/modelisation-menaces.md` §2) aide à cibler.
3. **Examiner** chaque axe sélectionné avec sa checklist jusqu'au palier visé, en croisant avec la cible (section « Synthèse par axe » du fichier de cible). Chercher **la preuve dans le code ou la configuration** pour chaque contrôle : présent / partiel / absent / non vérifiable.
4. **Outiller** quand c'est possible et autorisé : SCA/SAST/secrets/IaC sur le dépôt, `scripts/verifier_entetes_http.py` sur une URL de préprod fournie. Ne pas scanner de systèmes non explicitement confiés.
5. **Prioriser** : palier requis d'abord, puis gravité (vraisemblance × impact ; KEV/EPSS pour les dépendances, `methodes/priorisation-vulnerabilites.md`).
6. **Rédiger** le rapport (gabarit ci-dessous).

Gabarit :

```markdown
# Audit de sécurité — <application> — <date>
**Paramètres** : cibles <…> · axes <…> · palier visé <N> (justification) · conformité <…> · référentiel <…>
**Périmètre examiné** : <dépôts, dossiers, environnements> · **Hors périmètre / non vérifiable** : <…>

## Synthèse
- Niveau actuel estimé : palier <N-1 / N> ; principaux risques en 3 à 5 puces (impact métier).
- Les 5 actions les plus rentables, dans l'ordre.

## Tableau de bord par axe
| Axe | État (✅ conforme / ⚠️ partiel / ❌ absent / ❔ non vérifiable) | Constats P0–P1 |

## Constats
### [C-01] <titre court> — Priorité P0 — Palier requis 1
- **Axe / cible** : 3 / api · **Référentiels** : A01:2025 · API1 · ASVS V8 · CWE-639
- **Constat** : ce qui a été observé, avec chemin de fichier et ligne / configuration.
- **Risque** : scénario concret et impact.
- **Correction** : étapes précises (extrait de code ou de configuration), renvoi à la référence du skill.
- **Vérification** : test ou commande qui prouvera la correction.

## Contrôles en place (points forts)
## Écarts de conformité (si --conformite)
## Prochaines étapes (vers le palier suivant)
```

## 3. `durcir` — appliquer les corrections dans le code et la configuration

Déroulé :
1. Si aucun audit récent n'existe, faire un **audit rapide** des axes sélectionnés pour établir la liste des changements, et la présenter brièvement avant d'agir si les changements sont nombreux ou risqués.
2. **Ordonner** : palier 1 d'abord ; changements à faible risque de régression d'abord (en-têtes en report-only, validation de schéma, requêtes paramétrées, durcissement de configuration), puis changements structurants (BFF, autorisation centralisée, chiffrement par enveloppe).
3. **Appliquer par petits lots cohérents** (un lot = un sujet : « autorisation par objet sur le module factures »), chacun avec :
   - le changement de code/configuration ;
   - un **test de sécurité** qui échouait avant et passe après (ex. test BOLA à deux comptes, test de signature de webhook, test d'en-têtes) ;
   - la mise à jour de la documentation (modèle de menaces, README sécurité) si une frontière change.
4. **Ne rien casser en production** :
   - politiques potentiellement bloquantes (CSP, WAF, admission Kubernetes, seccomp, NetworkPolicy deny-all, règles eBPF de blocage) livrées **en mode observation** avec la procédure de bascule en blocage ;
   - migrations de données (chiffrement de colonnes, rotation de clés) réversibles et scriptées ;
   - HSTS par paliers, jamais `preload` d'emblée.
5. **Secrets** : ne jamais écrire de secret réel dans le code ou la conversation ; utiliser des références au coffre et des valeurs d'exemple explicites. Si un secret exposé est trouvé : le signaler comme compromis et recommander sa révocation (la révocation elle-même est une action de l'équipe).
6. Exécuter les tests et les analyseurs ; corriger jusqu'au vert.
7. **Récapituler** (gabarit ci-dessous).

Gabarit de récapitulatif :

```markdown
# Durcissement — <application> — <date>
**Paramètres** : <…>
## Changements appliqués
| Lot | Axe | Fichiers | Ce qui change | Test ajouté | Mode (observation/blocage) |
## Actions restantes pour l'équipe
- Bascules en blocage à faire après observation (quand, comment vérifier).
- Actions hors code : révocation de secrets, configuration IdP/cloud, achats, contrats.
## Risques résiduels et prochaines étapes
```

Garde-fous : demander confirmation avant toute action destructrice ou irréversible (suppression de données, réécriture d'historique Git, changement de configuration de production, rotation effective de clés) ; ne pas désactiver un contrôle existant pour faire passer un test ; ne pas élargir de permissions « temporairement ».

## 4. `concevoir` — sécuriser une application dès la conception

Déroulé :
1. **Comprendre** le produit : utilisateurs et rôles, données, flux d'argent, intégrations, IA, exigences réglementaires, échelle ; déterminer le palier cible.
2. **Modéliser les menaces** (`methodes/modelisation-menaces.md`) : DFD, STRIDE, LINDDUN si données personnelles, scénarios prioritaires, menaces agents si IA.
3. **Choisir l'architecture de sécurité** par axe en suivant les fichiers d'axes et de cibles : IdP et modèle d'autorisation (RBAC/ABAC/ReBAC), patron BFF, stockage des secrets, chiffrement, isolation des workloads, journalisation, sauvegardes.
4. **Dériver les exigences** vérifiables (ASVS au niveau du palier, MASVS pour le mobile), avec les tests associés.
5. **Définir le pipeline** dès le départ : portes CI, SBOM, signature, admission.
6. **Rédiger** le dossier (gabarit ci-dessous), en signalant les choix structurants qui seront coûteux à changer plus tard (modèle d'autorisation multi-locataire, IdP, gestion des clés).

Gabarit :

```markdown
# Dossier de conception sécurisée — <application> — v<N>
**Palier cible** <N> (justification) · **Cibles** <…> · **Conformité** <…>
## Contexte, actifs et objectifs de sécurité
## Modèle de menaces (DFD + menaces prioritaires)
## Architecture de sécurité par axe
| Axe | Décisions | Alternatives écartées et pourquoi |
## Exigences de sécurité (ID, exigence, référentiel, test)
## Pipeline DevSecOps
## Exploitation : journalisation, détection, sauvegardes, réponse à incident
## Décisions structurantes et risques acceptés
```

## 5. `revue` — revue de sécurité d'un changement (PR, diff)

Déroulé :
1. Lire le diff **et** le contexte nécessaire (fonctions appelées, middleware, modèles), pas seulement les lignes modifiées.
2. Appliquer les questions de revue de l'axe 4 §10, plus les points spécifiques de la cible (ex. nouvelle route API → `cibles/api.md` §3–§5 ; nouveau script tiers → `cibles/web.md` §8 ; nouvel outil d'agent → `cibles/ia.md` §5).
3. Signaler les changements de **frontière de confiance** (modèle de menaces à mettre à jour) et les **nouvelles dépendances** (à vérifier).
4. Classer chaque remarque : **bloquant** (faille exploitable, régression de sécurité), **important** (à corriger avant release), **suggestion**.
5. Proposer le correctif concret (extrait de code) et le test associé.

Gabarit :

```markdown
## Revue de sécurité — <PR / commit>
**Verdict** : ✅ OK · ⚠️ OK avec corrections · ⛔ À corriger avant fusion
### Bloquants
- `chemin/fichier.ext:L42` — <problème> → <correctif> (axe, référentiel)
### Importants
### Suggestions
### Impact sur le modèle de menaces / nouvelles dépendances
### Tests de sécurité à ajouter
```

Rester proportionné : une petite PR sans impact de sécurité reçoit une réponse courte (« Rien de bloquant ; point d'attention : … »).

## 6. `plan` — feuille de route vers un palier

Déroulé :
1. Établir l'état actuel (audit rapide ou rapport existant) et le palier cible.
2. Lister les écarts par axe ; regrouper en **chantiers** (ex. « identité moderne », « chaîne logicielle », « résilience »).
3. Ordonner : écarts du palier inférieur d'abord, puis par réduction de risque par unité d'effort, en tenant compte des dépendances (pas d'admission d'images signées avant la signature en CI ; pas de red team avant les pentests corrigés).
4. Estimer grossièrement l'effort (S/M/L) et identifier les décisions ou achats nécessaires.
5. Intégrer les échéances réglementaires (CRA septembre 2026 / décembre 2027, certificats 100 jours en mars 2027 puis 47 jours en mars 2029, PQC avant 2030).

Gabarit :

```markdown
# Feuille de route sécurité — <application/organisation> — palier <actuel> → <cible>
## Échéances externes
## Chantiers
| # | Chantier | Axe(s) | Palier | Effort | Dépend de | Échéance | Indicateur de réussite |
## Trimestre 1 / 2 / 3 / 4 (ou Maintenant / Ensuite / Plus tard)
## Décisions et budget nécessaires
## Indicateurs de suivi
```

## 7. Règles communes à tous les modes

- **Annoncer les paramètres retenus** (et les valeurs déduites) en une ligne au début.
- **Lire uniquement les références nécessaires** : les fichiers des axes et cibles sélectionnés, plus `paliers.md` si le palier doit être déduit, plus les fichiers de conformité/méthode demandés. Ne pas charger les 25 fichiers pour une question ciblée.
- **Le serveur décide** : tout contrôle client est complété par une vérification serveur.
- **Preuves** : citer fichiers, lignes et configurations ; distinguer clairement « vérifié », « supposé » et « non vérifiable ».
- **Proportionnalité** : recommandations au niveau du palier ; au-delà, les marquer « trajectoire ».
- **Actualité** : les versions de standards, les dates réglementaires et les durées de certificats évoluent ; quand une affirmation datée conditionne une décision (échéance légale, version d'un référentiel), recommander de la vérifier à la source.
- **Limites** : pas de tests offensifs sur des systèmes non explicitement autorisés, pas de code d'exploitation, pas d'avis juridique (les fichiers de conformité traduisent les obligations en mesures techniques).
