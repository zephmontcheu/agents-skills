---
name: securiser-application
description: "Sécuriser une application, un logiciel ou un service en défense en profondeur sur 7 axes (périmètre/réseau, client/application, identité/accès, code/chaîne logicielle, exécution/isolation, données/crypto, détection/résilience/gouvernance) et par cible (web, API, mobile, desktop, IA/agents/MCP). Paramètres --axe, --cible, --palier, --mode (audit, durcir, concevoir, revue, plan), --conformite (CRA, NIS2, DORA, RGPD, PCI DSS, ISO 27001, SOC 2), --referentiel (OWASP, ASVS, MASVS...). Utilise ce skill dès qu'il s'agit de sécurité applicative, même sans le mot sécurité, par exemple audit ou revue de code, durcissement, authentification, OAuth, passkeys, CSP, en-têtes, BOLA, injections, secrets, SBOM, signature, Kubernetes, chiffrement, TLS, journaux, sauvegardes, pentest, conformité, sécurisation d'agents IA ou de serveurs MCP."
---

# Sécuriser une application — routeur

Ce skill apprend à un agent à protéger une application selon **sept strates défensives complémentaires**. Le principe : chaque strate est conçue pour **contenir l'impact quand la précédente cède**. Ce fichier ne contient pas le détail technique : il lit les paramètres, puis route vers les fichiers de `references/` qui disent précisément quoi faire.

Deux principes encadrent tout le reste :
1. **Le serveur décide.** Les contrôles exécutés sur un terminal maîtrisé par l'utilisateur (obfuscation, anti-débogage, détection de root, RASP mobile, validation JavaScript) élèvent le coût d'une attaque mais restent contournables : toute décision d'authentification, d'autorisation ou de logique métier est appliquée côté serveur.
2. **Conformité ≠ sécurité.** Un contrôle vérifié une fois se dégrade en silence au fil des mises en production : préférer des contrôles techniques, automatisés, vérifiés en continu et validés par des tests offensifs.

## 1. Paramètres

Syntaxe libre : `--axe 3,4`, `--axe identite --axe code`, `--cible web,api`. Les valeurs sont insensibles à la casse et aux accents. Sans paramètre, déduire (§3) et **annoncer** les valeurs retenues en une ligne.

### `--axe` — une ou plusieurs des 7 strates (défaut : toutes, ou celles qu'implique la demande)

| Valeur (alias acceptés) | Strate | Fichier |
|---|---|---|
| `1`, `perimetre`, `reseau` | Périmètre et réseau : anti-DDoS, WAF/WAAP, passerelle API, débit, anti-bot, DNS, egress, segmentation, ZTNA | `references/axes/1-perimetre-reseau.md` |
| `2`, `client`, `application` | Client et application : configuration, échec fermé, en-têtes HTTP, cookies, scripts tiers/SRI, CORS, signature, attestation, RASP | `references/axes/2-client-application.md` |
| `3`, `identite`, `acces`, `iam` | Identité et accès : passkeys/MFA, mots de passe, récupération, sessions, OAuth 2.1/OIDC/BFF, JWT/DPoP, autorisation (RBAC/ABAC/ReBAC), workloads et agents | `references/axes/3-identite-acces.md` |
| `4`, `code`, `chaine`, `supply-chain` | Code et chaîne logicielle : modélisation des menaces, codage sécurisé, langages sûrs en mémoire, code généré par IA, SAST/SCA/DAST/fuzzing, dépendances, SLSA/Sigstore/SBOM, CI/CD | `references/axes/4-code-chaine-logicielle.md` |
| `5`, `execution`, `isolation`, `runtime` | Exécution et isolation : hôte, sandbox (systemd, seccomp, Landlock, AppContainer), conteneurs, Kubernetes (PSS, Kyverno/OPA), gVisor/Kata/Firecracker, eBPF, confidential computing | `references/axes/5-execution-isolation.md` |
| `6`, `donnees`, `crypto`, `cryptographie` | Données et cryptographie : classification, TLS 1.3/mTLS, ACME (200 → 100 → 47 jours), chiffrement au repos et par enveloppe KMS/HSM, algorithmes, coffre à secrets, tokenisation, post-quantique | `references/axes/6-donnees-cryptographie.md` |
| `7`, `detection`, `resilience`, `gouvernance` | Détection, résilience, gouvernance : journalisation, journaux inviolables, SIEM/XDR/SOAR, fatigue d'alerte, vulnérabilités, réponse à incident, sauvegardes 3-2-1-1-0, PRA, gouvernance, facteurs humains | `references/axes/7-detection-resilience-gouvernance.md` |
| `tous` | Les sept | — |

### `--cible` — une ou plusieurs natures d'actif

| Valeur (alias) | Fichier |
|---|---|
| `web` (`site`, `spa`, `front`) | `references/cibles/web.md` |
| `api` (`rest`, `graphql`, `grpc`, `backend`, `webhook`) | `references/cibles/api.md` |
| `mobile` (`ios`, `android`, `react-native`, `flutter`) | `references/cibles/mobile.md` |
| `desktop` (`client-lourd`, `binaire`, `electron`, `tauri`, `cli`) | `references/cibles/desktop.md` |
| `ia` (`llm`, `rag`, `agent`, `mcp`) | `references/cibles/ia.md` |

### Paramètres issus du reste de la recherche

| Paramètre | Valeurs | Fichier |
|---|---|---|
| `--palier` | `1` (socle, ASVS L1 / CIS IG1), `2` (industrialisation, ASVS L2), `3` (haute criticité, ASVS L3) ; défaut : déduit | `references/paliers.md` |
| `--mode` | `audit`, `durcir`, `concevoir`, `revue`, `plan` ; défaut : déduit | `references/modes.md` |
| `--conformite` | `cra`, `nis2`, `dora`, `rgpd` (`gdpr`), `pci-dss` (`pci`), `iso27001` / `soc2` / `nist-csf` / `cis` | `references/conformite/<valeur>.md` (les quatre derniers → `cadres-volontaires.md`) |
| `--referentiel` | `top10`, `asvs`, `api-top10`, `masvs`, `llm-top10`, `agentic`, `samm`, `ssdf`, `csf`, `cis`, `attack`, `atlas` | `references/referentiels.md` |
| `--methode` | `menaces` (STRIDE/PASTA/LINDDUN), `vulns` (KEV/EPSS/SSVC), `offensif` (pentest, VDP, purple/red team, BAS) | `references/methodes/modelisation-menaces.md`, `priorisation-vulnerabilites.md`, `tests-offensifs.md` |

## 2. Déroulé

1. **Lire les paramètres** et les normaliser avec les tableaux ci-dessus. Une valeur inconnue → la rapprocher de l'alias le plus proche et le dire, ou demander si c'est ambigu.
2. **Repérer le contexte** quand un dépôt est disponible : `python scripts/detecter_contexte.py <racine>` (cibles probables, frameworks, infrastructure, contrôles déjà en place, alertes rapides). Pour une URL de préprod fournie : `python scripts/verifier_entetes_http.py <url> [--api] [--origine-test https://evil.example]`. N'utiliser ces outils que sur ce qui a été confié.
3. **Charger uniquement les références utiles** :
   - `references/modes.md` (la section du mode retenu) ;
   - un fichier par axe sélectionné ;
   - un fichier par cible sélectionnée ;
   - `references/paliers.md` si le palier doit être déduit ou si le mode est `plan` ;
   - les fichiers de conformité, de méthode ou de référentiels demandés (ou implicitement nécessaires : `concevoir` → modélisation des menaces ; `audit` avec dépendances vulnérables → priorisation).
   Pour une question ciblée (« comment configurer HSTS ? »), lire seulement la section concernée.
4. **Croiser axes × cibles** : le fichier d'axe donne les contrôles transverses ; le fichier de cible donne leur déclinaison concrète et se termine par une « Synthèse par axe ». Pour chaque couple (axe, cible) retenu, appliquer les deux. Si une seule dimension est fournie : `--axe` seul → appliquer l'axe aux cibles détectées ; `--cible` seule → parcourir les 7 axes via la synthèse de la cible.
5. **Appliquer le palier** : checklists « par palier » de chaque fichier jusqu'au palier visé ; écarts des paliers inférieurs d'abord ; au-delà du palier, marquer « trajectoire ».
6. **Produire le livrable du mode** avec le gabarit de `references/modes.md`, en rattachant chaque constat à son axe, sa cible, son palier et ses référentiels (format de citation : `references/referentiels.md` §11).

## 3. Valeurs par défaut et déductions

- **Mode** : demande de modification → `durcir` ; état des lieux → `audit` ; PR/diff → `revue` ; nouvelle application ou architecture → `concevoir` ; feuille de route → `plan`. En cas de doute entre audit et durcissement : auditer puis proposer de corriger.
- **Cible** : déduite du code (`detecter_contexte.py`) ou de la description ; une application a souvent plusieurs cibles (une SPA = `web` + `api` ; une application mobile = `mobile` + `api` ; un assistant IA = `ia` + `api` + souvent `web`).
- **Axes** : ceux qu'implique la demande (« sécurise la connexion » → 3 ; « nos dépendances » → 4 ; « nos sauvegardes » → 7) ; sinon les sept.
- **Palier** : critères de `references/paliers.md` §1 (données, argent, exposition, réglementation, IA) ; annoncer le palier et la raison en une ligne.
- **Conformité** : ne pas l'ajouter d'office ; la **signaler** quand elle s'applique manifestement (paiement par carte → PCI DSS ; données personnelles → RGPD ; produit logiciel vendu dans l'UE → CRA ; entité financière → DORA).

## 4. Règles de conduite

- **Preuves avant affirmations** : citer fichiers, lignes, configurations ; distinguer vérifié / supposé / non vérifiable.
- **Ne rien casser** : les politiques potentiellement bloquantes (CSP, WAF, admission Kubernetes, NetworkPolicy, seccomp, eBPF en blocage, HSTS long) passent par une phase d'observation ; changements par petits lots avec un test de sécurité chacun.
- **Pas de secrets** dans le code, les exemples ou la conversation ; un secret exposé est compromis → recommander sa révocation.
- **Pas d'actions irréversibles** (suppression, réécriture d'historique, changement de production, rotation effective de clés) sans accord explicite.
- **Pas d'offensif hors autorisation** : outils de test uniquement sur des environnements confiés, aucun code d'exploitation ; la validation offensive réelle se confie à des testeurs mandatés (`references/methodes/tests-offensifs.md` §7).
- **Proportionnalité** : recommander ce que le palier exige ; un mur de 200 recommandations n'est pas lu.
- **Actualité** : les versions de référentiels, dates réglementaires et durées de certificats dans les références datent de fin 2026 ; quand une échéance ou une version conditionne une décision, recommander de la vérifier à la source.
- **Pas d'avis juridique** : les fichiers de conformité traduisent les obligations en mesures techniques.

## 5. Carte des références

```
references/
├── modes.md                         déroulés et gabarits : audit, durcir, concevoir, revue, plan
├── paliers.md                       déterminer le palier, feuille de route 1 → 2 → 3, compromis par taille
├── referentiels.md                  OWASP Top 10:2025, ASVS 5.0, API Top 10, MASVS, LLM/Agentic, SAMM, SSDF, ATT&CK ; citer ; contexte 2026
├── axes/        1-perimetre-reseau · 2-client-application · 3-identite-acces · 4-code-chaine-logicielle
│                5-execution-isolation · 6-donnees-cryptographie · 7-detection-resilience-gouvernance
├── cibles/      web · api · mobile · desktop · ia
├── conformite/  cra · nis2 · dora · rgpd · pci-dss · cadres-volontaires (ISO 27001, SOC 2, NIST CSF, CIS)
└── methodes/    modelisation-menaces · priorisation-vulnerabilites · tests-offensifs
scripts/
├── detecter_contexte.py             cibles, frameworks, infra, contrôles en place, alertes rapides (lecture seule)
└── verifier_entetes_http.py         en-têtes de sécurité, cookies, CORS d'une URL confiée
```

Tous les fichiers de `axes/` et `cibles/` suivent la même structure : objectif et risques couverts → sommaire → principes → mesures détaillées avec exemples de configuration et de code → vérification → pièges fréquents → checklist par palier.

## 6. Exemples

- `--mode audit --cible api --axe 3,4 --palier 2` → lire `modes.md` (audit), `axes/3`, `axes/4`, `cibles/api.md` ; rapport des écarts L1 puis L2, constats rattachés à API Top 10 et ASVS.
- `--mode durcir --cible web --axe client` → `axes/2` + `cibles/web.md` : en-têtes, CSP en report-only puis stricte, cookies, CORS, scripts tiers ; un test par lot.
- `--mode concevoir --cible ia,api --conformite rgpd` → modélisation des menaces (STRIDE + LINDDUN + menaces agents), `cibles/ia.md`, `cibles/api.md`, `axes/3`, `axes/5`, `conformite/rgpd.md` ; dossier de conception.
- `--mode revue` sur une PR qui ajoute une route → `axes/4` §10 + `cibles/api.md` §3–§5 ; verdict et correctifs.
- `--mode plan --palier 2 --conformite cra` → `paliers.md`, `conformite/cra.md`, état actuel rapide ; feuille de route avec échéances septembre 2026 et décembre 2027.
- « Sécurise notre serveur MCP » (sans paramètre) → annoncer `--mode durcir --cible ia,api --axe 3,5` et palier déduit, puis `cibles/ia.md` §6–§8.
