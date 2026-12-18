# Axe 4 — Code et chaîne logicielle

> Objectif : éliminer les failles avant qu'elles n'existent (conception), empêcher leur introduction (codage, revue, tests automatisés bloquants), et garantir que ce qui tourne en production est exactement ce qui a été revu et compilé (chaîne d'approvisionnement).
> Actifs concernés : logiciels distribués, applications web/mobiles, backends, bibliothèques, pipelines CI/CD.
> Risques couverts : injections, désérialisation, failles mémoire, conception non sécurisée, dépendances compromises ou hallucinées (slopsquatting), confusion de dépendances, pipeline CI détourné, artefacts falsifiés, secrets dans le code.
> Correspondances : OWASP A03 (chaîne logicielle), A05 (injection), A06 (conception), A08 (intégrité) · ASVS 5.0 V1 (Encodage), V2 (Validation), V5 (Fichiers), V15 (Code et architecture) · NIST SSDF SP 800-218 (+ 800-218A pour l'IA) · OWASP SAMM · SLSA v1.x.

## Sommaire
1. Concevoir avant de coder : modélisation des menaces
2. Règles de codage sécurisé (validation, encodage, injections)
3. Langages sûrs en mémoire et durcissement du code natif
4. Code généré par IA
5. Secrets et code source
6. La chaîne de tests automatisés (DevSecOps)
7. Gestion des dépendances
8. Intégrité de la chaîne : SLSA, Sigstore, SBOM, VEX
9. Durcissement du pipeline CI/CD
10. Revue de code orientée sécurité
11. Vérification
12. Pièges fréquents
13. Checklist par palier

---

## 1. Concevoir avant de coder : modélisation des menaces

La façon la moins chère de corriger une faille est qu'elle n'existe jamais. Pour chaque nouvelle fonctionnalité qui touche une frontière de confiance (nouvelle entrée externe, nouveau flux de données sensibles, nouvelle intégration tierce, nouveau rôle), produire un modèle de menaces léger :
- **STRIDE** par défaut sur le diagramme de flux de données (quelques heures) ;
- **LINDDUN** en complément dès que des données personnelles circulent (alimente l'AIPD RGPD) ;
- **PASTA** pour les systèmes critiques ou réglementés (relie chaque scénario à l'impact métier).

Le modèle produit des **exigences vérifiables** (tests, règles de politique, critères d'acceptation). Il est **revu automatiquement** quand une frontière de confiance change : un diagramme figé crée une fausse confiance. Méthode complète et gabarits : `methodes/modelisation-menaces.md`.

## 2. Règles de codage sécurisé (validation, encodage, injections)

**Validation des entrées** (toute donnée qui franchit une frontière de confiance : requête HTTP, fichier, message de file, réponse d'API tierce, sortie de LLM) :
- Valider tôt, contre un **schéma en liste blanche** (types, longueurs, formats, énumérations, bornes numériques) : Pydantic, Zod, JSON Schema, Bean Validation, FluentValidation.
- Rejeter plutôt que « nettoyer » ; normaliser (Unicode NFC, décodage) **avant** de valider.
- Valider la logique métier (quantité > 0, date de fin > date de début, montant ≤ plafond) côté serveur.

**Encodage des sorties selon le contexte** (la vraie défense contre l'injection) :
- HTML : moteur de templates à échappement automatique (Jinja2 autoescape, Thymeleaf, Razor, React JSX). Les échappatoires (`|safe`, `dangerouslySetInnerHTML`, `v-html`, `bypassSecurityTrustHtml`, `th:utext`, `Html.Raw`) sont interdites sauf avec un assainisseur (DOMPurify, bleach/nh3) et une revue.
- Attribut, JavaScript, URL, CSS : encodeur dédié à chaque contexte ; ne jamais construire de JavaScript par concaténation.

**Injections par famille** :
| Puits | À faire | À ne jamais faire |
|---|---|---|
| SQL | Requêtes paramétrées / ORM ; identifiants dynamiques (nom de colonne de tri) par liste blanche | Concaténation, `format()`, f-strings dans une requête |
| NoSQL | Typage strict des entrées (refuser les objets là où une chaîne est attendue : `{"$ne": null}`) | Passer le JSON brut comme filtre |
| Commandes OS | API sans shell avec tableau d'arguments (`subprocess.run([...], shell=False)`, `execFile`) ; `--` avant les arguments utilisateur | `shell=True`, `os.system`, `exec` avec chaîne |
| Templates serveur (SSTI) | Templates fixes, données en variables | Compiler un template construit à partir d'une entrée |
| LDAP / XPath | Échappement dédié, requêtes paramétrées | Concaténation |
| XML | Parseur avec DTD et entités externes désactivées (defusedxml, `XMLConstants.FEATURE_SECURE_PROCESSING`) | Parseur par défaut sur XML non fiable (XXE) |
| Désérialisation | Formats de données simples (JSON) + schéma ; listes blanches de classes si inévitable | `pickle`, `yaml.load` non sûr, `BinaryFormatter`, `ObjectInputStream` sur données non fiables |
| Chemins de fichiers | Résoudre le chemin canonique et vérifier qu'il reste sous la racine autorisée ; identifiants générés côté serveur | Joindre directement un nom fourni (`../../etc/passwd`) |
| Expressions régulières | Bornes sur la taille d'entrée, moteurs linéaires (RE2) pour les regex sur entrées non fiables | Regex à backtracking catastrophique (ReDoS) |
| Évaluation dynamique | Interdite | `eval`, `Function()`, `exec`, réflexion pilotée par l'entrée |

```python
# Commande OS sans shell, arguments séparés, entrée validée
import re, subprocess
if not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", nom_fichier):
    raise ValueError("nom invalide")
subprocess.run(["convert", "--", f"/data/in/{nom_fichier}", "/data/out/vignette.png"],
               check=True, timeout=30, shell=False)
```

Autres règles :
- **Crypto** : jamais de cryptographie maison ; bibliothèques de haut niveau (libsodium, Tink, `cryptography` recettes Fernet/AESGCM) — voir axe 6.
- **Aléa** : générateur cryptographique pour tout jeton (`secrets`, `crypto.randomBytes`, `SecureRandom`), jamais `random`/`Math.random`.
- **Comparaisons** de secrets en temps constant (`hmac.compare_digest`).
- **Gestion d'erreurs** en échec fermé (axe 2, §3).
- **Concurrence** : transactions, verrous, idempotence sur les opérations à enjeu.

## 3. Langages sûrs en mémoire et durcissement du code natif

Une large part des vulnérabilités critiques des systèmes, navigateurs et composants réseau vient de la gestion mémoire en C/C++. Les recommandations CISA/NSA (2025) poussent les langages sûrs en mémoire (Rust, Go, Java, C#, Swift, Kotlin) pour les nouveaux développements et un plan de migration des composants critiques. Côté Android, la part des vulnérabilités mémoire est passée de 76 % (2019) à moins de 20 % (2025) en écrivant le nouveau code en Rust.

À faire :
- Nouveaux **parseurs, décodeurs de formats, composants réseau exposés** : langage sûr en mémoire par défaut.
- La sûreté mémoire n'est pas une immunité : Rust ne prévient ni les erreurs de logique, ni les TOCTOU, ni les défauts dans les blocs `unsafe` (à minimiser, documenter, revoir et fuzzer), ni les paquets malveillants sur crates.io. Activer `#![forbid(unsafe_code)]` dans les crates qui n'en ont pas besoin ; `cargo audit`, `cargo deny`, `cargo vet`.
- Code C/C++ existant — options de compilation et d'édition de liens :
  - GCC/Clang : `-O2 -D_FORTIFY_SOURCE=3 -fstack-protector-strong -fstack-clash-protection -fcf-protection=full -fPIE -pie -Wl,-z,relro,-z,now -Wl,-z,noexecstack -Wformat -Wformat-security -Werror=format-security` (ARM64 : `-mbranch-protection=standard`). Voir le guide OpenSSF « Compiler Options Hardening ».
  - MSVC : `/GS /guard:cf /DYNAMICBASE /HIGHENTROPYVA /NXCOMPAT /CETCOMPAT /sdl`, et Spectre si pertinent.
  - Tests avec sanitizers (`-fsanitize=address,undefined`) en CI et fuzzing continu (§6).
- Vérifier le binaire : `checksec --file=app` (Linux), `winchecksec` (Windows).

## 4. Code généré par IA

Le code produit par des assistants compile presque toujours mais échoue fréquemment aux tests de sécurité (de l'ordre d'un cas sur deux selon les évaluations publiées), et une part significative des paquets qu'ils recommandent **n'existe pas** — ce que les attaquants exploitent en enregistrant ces noms (slopsquatting).

Politique à appliquer (et à suivre soi-même quand l'agent écrit du code) :
- Traiter tout code généré comme **non fiable** : la personne qui le fusionne en est responsable.
- Revue humaine renforcée sur l'authentification, l'autorisation, la cryptographie, la désérialisation, les requêtes et les commandes.
- **Chaque nouvelle dépendance est vérifiée avant installation** : existence sur le registre officiel, nom exact (pas de typosquatting), ancienneté, mainteneurs, nombre de téléchargements, dépôt source lié, absence de scripts d'installation suspects.
- Les analyseurs (SAST, SCA, secrets) fonctionnent en **portes bloquantes**, y compris sur le code généré.
- Ne jamais coller de secrets ou de code confidentiel dans un assistant non approuvé (Shadow AI, axe 7).

## 5. Secrets et code source

À faire :
- **Aucun secret dans le dépôt**, les images, les fichiers de configuration versionnés, les journaux ou le code client. Les secrets viennent d'un coffre (Vault, Secrets Manager, Key Vault, Secret Manager) injectés à l'exécution, ou mieux remplacés par une identité fédérée (axe 3, §10).
- **Détection avant le commit** (hook pre-commit `gitleaks protect --staged` ou `trufflehog`) **et** en CI sur tout l'historique ; activer la protection au push du fournisseur (GitHub Push Protection, GitLab Secret Detection).
- Un secret poussé sur un dépôt partagé est **compromis** : le révoquer et le remplacer immédiatement ; nettoyer l'historique ne suffit pas (clones, forks, caches).
- `.gitignore` et `.dockerignore` couvrant `.env`, clés, fichiers de credentials ; BuildKit `--secret` pour les secrets de build (jamais `ARG`/`ENV`).

## 6. La chaîne de tests automatisés (DevSecOps)

Aucun outil ne couvre seul toutes les classes de failles ; on combine des techniques dont les angles morts se compensent.

| Technique | Quand | Outils (exemples) | Force | Angle mort |
|---|---|---|---|---|
| SAST | Chaque PR | Semgrep, CodeQL, SonarQube, Bandit, gosec | Tout le code, ligne exacte | Faux positifs, logique métier, configuration |
| SCA | Chaque build | OSV-Scanner, Trivy, Grype, Dependabot, Renovate, npm audit, pip-audit | Rapide, SBOM, licences | Bruit sur le transitif non atteignable, zero-days |
| Secrets | Pre-commit + PR + historique | gitleaks, trufflehog | Bloque l'exposition | Révocation toujours nécessaire |
| IaC & conteneurs | Chaque PR | Trivy config, Checkov, KICS, Hadolint, kube-linter | Mauvaises configurations avant déploiement | Dérive manuelle en production |
| DAST | Préprod (nuit / avant release) | OWASP ZAP (baseline + API scan avec OpenAPI), Nuclei (modèles maîtrisés) | Indépendant du langage, configuration réelle | Couverture partielle SPA/API authentifiées, pas de ligne de code |
| IAST | Pendant les tests QA | Agents IAST commerciaux, Contrast | Très peu de faux positifs | Dépend de la couverture des tests |
| Fuzzing | Continu sur parseurs et code natif | libFuzzer, AFL++, cargo-fuzz, Jazzer, `go test -fuzz`, Atheris, OSS-Fuzz / ClusterFuzzLite | Failles profondes | Harnais à écrire, peu de logique métier |
| ASPM | Transverse | DefectDojo, plateformes ASPM | Déduplique, corrèle avec l'atteignabilité | Dépend de l'inventaire |

Règles de mise en œuvre :
- **Portes bloquantes** sur : secrets détectés, vulnérabilité KEV ou critique atteignable, règle SAST de sévérité haute sur le code modifié, mauvaise configuration IaC critique. Le reste alimente un backlog priorisé (`methodes/priorisation-vulnerabilites.md`).
- Analyser **le diff** sur les PR (rapide, peu de bruit) et **tout le dépôt** chaque nuit.
- Chaque exception est explicite, justifiée, datée, avec propriétaire (fichier de suppression versionné), jamais un `--ignore-all`.
- Résultats au format SARIF centralisés.

Exemple GitHub Actions (versions à épingler par SHA en vrai, voir §9) :

```yaml
name: securite
on: [pull_request]
permissions: { contents: read, security-events: write }
jobs:
  analyses:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@<sha>
        with: { fetch-depth: 0 }
      - name: Secrets
        uses: gitleaks/gitleaks-action@<sha>
      - name: SAST
        run: pipx run semgrep scan --config p/default --error --sarif -o semgrep.sarif
      - name: Dépendances
        # image épinglée (jamais de "curl | sh" dans un pipeline de sécurité)
        run: docker run --rm -v "$PWD:/src" ghcr.io/google/osv-scanner@sha256:<digest> scan --recursive /src
      - name: IaC et Dockerfile
        run: docker run --rm -v "$PWD:/src" aquasec/trivy:<version> config --exit-code 1 --severity HIGH,CRITICAL /src
      - uses: github/codeql-action/upload-sarif@<sha>
        with: { sarif_file: semgrep.sarif }
```

## 7. Gestion des dépendances

Les campagnes 2025 sur npm (vol de jetons via dépendances transitives, confusion de dépendances, empoisonnement de bibliothèques très utilisées) ont fait des dépendances le périmètre prioritaire.

À faire :
- **Fichiers de verrouillage** versionnés et installation stricte en CI (`npm ci`, `pnpm install --frozen-lockfile`, `pip install --require-hashes -r requirements.txt`, `poetry install --sync`, `go mod verify`, `cargo build --locked`).
- **Scripts d'installation** désactivés par défaut (`npm config set ignore-scripts true` / `.npmrc`, `pnpm` `onlyBuiltDependencies`) ; autoriser au cas par cas.
- **Confusion de dépendances** : espaces de noms réservés (scopes npm `@monorg/`), registre privé configuré comme **unique** source avec proxy vers le public, jamais de `--extra-index-url` qui mélange privé et public en pip.
- **Délai de maturité** : ne pas adopter une version publiée depuis moins de quelques jours (option de cooldown de Renovate/Dependabot, `minimumReleaseAge`) — la plupart des paquets malveillants sont retirés en quelques heures/jours.
- **Analyse comportementale à l'installation** pour les écosystèmes à risque (outils type Socket, OpenSSF Package Analysis, ou au minimum revue des nouveaux paquets).
- **Hygiène** : supprimer les dépendances inutilisées, préférer les bibliothèques maintenues et à faible surface, vérifier le score OpenSSF Scorecard des dépendances critiques.
- **Mises à jour** automatisées (Renovate, Dependabot) avec tests ; correctifs de sécurité fusionnés selon les SLA de priorisation.
- **Images de base** : épinglées par digest, reconstruites régulièrement, minimales (distroless, axe 5).

## 8. Intégrité de la chaîne : SLSA, Sigstore, SBOM, VEX

**SLSA (Supply-chain Levels for Software Artifacts)** — piste Build :
- L1 : provenance générée automatiquement (qui a construit quoi, à partir de quelles entrées).
- L2 : build sur une plateforme hébergée qui **signe** la provenance (protège contre la falsification après le build).
- L3 : builds isolés et éphémères, clés de signature inaccessibles aux étapes définies par l'utilisateur (protège contre la falsification pendant le build).
La version 1.2 ajoute une piste **Source** : contrôle de version immuable (L1), historique conservé et attesté (L2), protections de branche et revues appliquées techniquement en continu (L3), revue à deux personnes contre la menace interne (niveau supérieur selon les profils).

Mise en œuvre GitHub (exemple) :

```yaml
permissions: { id-token: write, contents: read, attestations: write, packages: write }
steps:
  - uses: actions/checkout@<sha>
  - run: make build                        # produit dist/app.tar.gz
  - uses: actions/attest-build-provenance@<sha>
    with: { subject-path: dist/app.tar.gz }
# Vérification côté consommateur :
#   gh attestation verify dist/app.tar.gz --repo mon-org/mon-depot
```

**Sigstore** (signature sans clé persistante) : Cosign signe artefacts, images et attestations ; Fulcio délivre un certificat de courte durée lié à l'identité OIDC du pipeline ; Rekor enregistre chaque signature dans un journal de transparence public.

```bash
# Signature d'une image par digest dans la CI (identité OIDC du workflow)
cosign sign --yes ghcr.io/mon-org/api@sha256:<digest>
# Attacher un SBOM comme attestation
cosign attest --yes --type cyclonedx --predicate sbom.cdx.json ghcr.io/mon-org/api@sha256:<digest>
# Vérification (en CD ou à l'admission Kubernetes) : identité ET émetteur exacts
cosign verify ghcr.io/mon-org/api@sha256:<digest> \
  --certificate-identity "https://github.com/mon-org/api/.github/workflows/release.yml@refs/heads/main" \
  --certificate-oidc-issuer "https://token.actions.githubusercontent.com"
```

L'admission Kubernetes doit **refuser** les images non signées par l'identité attendue (Kyverno `verifyImages`, Sigstore policy-controller ; axe 5).

**SBOM** (inventaire lisible par machine des composants directs et transitifs) :
- Un SBOM par version publiée, généré **au build** à partir de l'artefact réel (Syft, Trivy, cdxgen, plugins CycloneDX Maven/Gradle/npm).
- Formats : **CycloneDX** (ECMA-424, natif sécurité : vulnérabilités, VEX, CBOM, ML-BOM) ou **SPDX** (ISO/IEC 5962, historique licences, SPDX 3.0 avec profils sécurité/IA). Les régulateurs acceptent les deux en versions récentes (CycloneDX 1.6+ ou SPDX 3.0.1+, JSON/XML). Générer directement le format attendu (une conversion perd des métadonnées) et conserver l'original.
- Le SBOM est signé/attesté avec l'artefact et conservé (le CRA exigera un SBOM pour les produits avec éléments numériques, voir `conformite/cra.md`).

```bash
syft dir:. -o cyclonedx-json=sbom.cdx.json
syft ghcr.io/mon-org/api@sha256:<digest> -o spdx-json=sbom.spdx.json
grype sbom:sbom.cdx.json --fail-on high
```

**VEX** (Vulnerability Exploitability eXchange) : publier le statut d'exploitabilité (`not_affected` avec justification, `affected`, `fixed`, `under_investigation`) des CVE présentes dans le SBOM, pour que clients et scanners filtrent le bruit.

**Nuance capitale** : lors de certaines vagues d'attaques npm de 2025, des paquets malveillants avaient une provenance SLSA valide car l'attaquant publiait depuis un compte ou un workflow légitime détourné. **La provenance prouve l'intégrité du processus de build, pas l'innocuité du code.** Elle se combine avec l'analyse comportementale, la vérification des registres et les tests de sécurité.

## 9. Durcissement du pipeline CI/CD

Le pipeline a les clés de la production : c'est une cible de premier rang.

À faire :
- **Actions/plugins tiers épinglés par SHA complet** (pas par tag mutable) ; liste blanche d'actions autorisées au niveau de l'organisation ; Renovate pour les mettre à jour.
- **Permissions minimales** du jeton CI : `permissions: {}` au niveau du workflow puis ajout explicite par job (`contents: read` par défaut).
- **Code non fiable** : ne jamais exécuter le code d'une PR de fork avec des secrets (`pull_request_target` + checkout du head de la PR est un antipattern classique) ; workflows de PR sans secrets.
- **Injection dans les scripts** : ne jamais interpoler `${{ github.event.* }}` (titre de PR, nom de branche) directement dans `run:` ; passer par une variable d'environnement.
- **Secrets** limités aux environnements protégés (approbation manuelle pour la production), remplacés autant que possible par la fédération OIDC.
- **Branches protégées** : revue obligatoire (2 relecteurs pour le code critique), statuts obligatoires (tests et portes de sécurité), pas de force-push, signatures de commits (`gitsign` ou clés SSH/GPG) si politique Source L2+.
- **Runners éphémères** et isolés (pas de runner auto-hébergé persistant partagé entre dépôts publics et privés).
- **Propriétaires de code** (CODEOWNERS) sur les fichiers de pipeline, d'infrastructure et de sécurité.
- Outils : `zizmor` ou `actionlint` pour auditer les workflows GitHub, OpenSSF Scorecard sur le dépôt.

## 10. Revue de code orientée sécurité

Questions à poser sur chaque changement (l'agent les applique en mode `revue`) :
1. Nouvelle entrée externe ? Validée par schéma ? Encodée en sortie selon le contexte ?
2. Nouvelle route ou nouvel accès à un objet ? Autorisation par objet et par fonction, refus par défaut ?
3. Requête, commande, template, chemin, désérialisation construits à partir d'une donnée externe ?
4. Secrets, jetons, données personnelles écrits dans un journal, une erreur, une URL, un cache ?
5. Exceptions qui ouvrent l'accès (échec ouvert) ? Délais et limites ?
6. Nouvelle dépendance vérifiée (§4, §7) ? Version épinglée ?
7. Crypto : bibliothèque de haut niveau, algorithmes approuvés, aléa cryptographique ?
8. Changement de frontière de confiance → modèle de menaces à mettre à jour ?
9. Tests de sécurité ajoutés (cas d'abus, BOLA, entrées malformées) ?

## 11. Vérification

| Contrôle | Comment vérifier |
|---|---|
| Portes CI actives | Ouvrir une PR de test contenant un faux secret au format AWS et une requête SQL concaténée → pipeline en échec |
| Verrouillage des dépendances | `npm ci` / `pip install --require-hashes` en CI ; aucun `latest` |
| Actions épinglées | `grep -R "uses:" .github/workflows | grep -v "@[0-9a-f]\{40\}"` → vide (hors actions locales) |
| SBOM | Présent dans chaque release, signé, format et version attendus |
| Signature | `cosign verify` avec identité et émetteur exacts réussit ; image non signée refusée à l'admission |
| Provenance | `gh attestation verify` / `slsa-verifier` réussit |
| Binaire natif durci | `checksec` : RELRO complet, PIE, canary, NX, FORTIFY |
| Modèle de menaces | Présent et daté pour chaque composant exposé ; mis à jour lors du dernier changement de frontière |

## 12. Pièges fréquents

- Analyseurs en mode « informatif » que personne ne lit ; ou l'inverse, des portes si bruyantes qu'elles sont contournées.
- Croire qu'un SBOM ou une provenance SLSA garantit que le code est sain.
- `pip install` avec `--extra-index-url` vers un index privé : confusion de dépendances.
- Effacer un secret de l'historique Git sans le révoquer.
- Actions tierces référencées par tag (`@v3`), modifiables par leur auteur ou un attaquant.
- `pull_request_target` qui exécute le code d'un fork avec les secrets du dépôt.
- Accepter sans vérification une dépendance suggérée par un assistant IA.
- SAST configuré sur un seul langage d'un monorepo polyglotte.

## 13. Checklist par palier

**Palier 1 — socle**
- [ ] SAST, SCA, détection de secrets et scan IaC en portes bloquantes dans la CI
- [ ] Fichiers de verrouillage, installation stricte, scripts d'installation désactivés par défaut
- [ ] SBOM (CycloneDX ou SPDX) généré par version
- [ ] Priorisation des correctifs par KEV puis EPSS
- [ ] Aucun secret dans le dépôt ; hook pre-commit ; révocation en cas de fuite
- [ ] Branches protégées, revue obligatoire, actions épinglées par SHA, permissions CI minimales
- [ ] Règles de codage : requêtes paramétrées, encodage contextuel, pas de désérialisation non fiable

**Palier 2 — industrialisation**
- [ ] Modélisation des menaces STRIDE (+ LINDDUN) à chaque évolution d'architecture
- [ ] SLSA Build L2/L3 + Source L3 ; signature Cosign ; vérification à l'admission
- [ ] DAST authentifié en préprod (ZAP + OpenAPI) ; ASPM pour dédupliquer
- [ ] Registre privé unique avec proxy, scopes réservés, délai de maturité des versions
- [ ] VEX publié pour les produits livrés
- [ ] Politique de code généré par IA appliquée et outillée

**Palier 3 — haute criticité**
- [ ] Langages sûrs en mémoire pour les nouveaux parseurs et composants exposés
- [ ] Fuzzing continu (OSS-Fuzz / ClusterFuzzLite) sur les parseurs et le code natif
- [ ] Revue à deux personnes et commits signés (Source L4 / menace interne)
- [ ] Analyse comportementale à l'installation des dépendances ; builds reproductibles si possible
- [ ] IAST ou RASP sur les services critiques

Voir aussi : `methodes/modelisation-menaces.md`, `methodes/priorisation-vulnerabilites.md`, axe 5 (admission des images signées), axe 6 (crypto), `conformite/cra.md` (SBOM, support, notification), `cibles/*` (puits spécifiques à chaque cible).
