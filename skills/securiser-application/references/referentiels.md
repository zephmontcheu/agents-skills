# Référentiels (`--referentiel …`) et contexte des menaces

> Ce fichier sert à **rattacher** chaque constat et chaque exigence à un identifiant de référentiel reconnu (pour qu'un auditeur, un client ou un régulateur s'y retrouve), et à choisir le bon référentiel selon la question posée. Les versions et chiffres ci-dessous reflètent l'état connu fin 2026 d'après la recherche source ; vérifier la version courante d'un référentiel avant de le citer dans un livrable officiel.

## Sommaire
1. Quel référentiel pour quelle question
2. OWASP Top 10:2025 (`top10`)
3. OWASP ASVS 5.0 (`asvs`)
4. OWASP API Security Top 10 2023 (`api-top10`)
5. OWASP MASVS v2 / MASWE / MASTG (`masvs`)
6. OWASP Top 10 LLM et Agentic (`llm-top10`, `agentic`)
7. OWASP SAMM (`samm`) et NIST SSDF (`ssdf`)
8. NIST CSF 2.0, CIS Controls, ISO 27001 (`csf`, `cis`, `iso27001`)
9. MITRE ATT&CK, ATLAS, CWE, CAPEC
10. Contexte des menaces 2026 (pour justifier les priorités)
11. Comment citer dans un livrable

---

## 1. Quel référentiel pour quelle question

| Besoin | Référentiel | Nature |
|---|---|---|
| Sensibiliser, prioriser les grandes familles de risques web | OWASP Top 10:2025 | Liste de sensibilisation (pas un standard d'exigences) |
| Exigences **testables** pour une application web/API, contractualisables | OWASP ASVS 5.0 | Standard de vérification (L1/L2/L3) |
| Risques propres aux API | OWASP API Security Top 10 | Liste de sensibilisation |
| Exigences mobiles | OWASP MASVS v2 + MASTG (tests) + MASWE (faiblesses) | Standard + guide de test |
| Applications LLM et agents | OWASP Top 10 LLM, OWASP Agentic Top 10, MITRE ATLAS | Listes de risques / base de techniques |
| Maturité du processus de développement sécurisé | OWASP SAMM, NIST SSDF (SP 800-218, + 800-218A IA générative) | Modèles de maturité / pratiques |
| Pilotage du risque cyber de l'organisation | NIST CSF 2.0 | Cadre de gouvernance |
| Priorisation des mesures techniques | CIS Controls v8.1 | Mesures priorisées (IG1–IG3) |
| Certification | ISO/IEC 27001:2022, SOC 2 | Systèmes de management / attestation |

Erreur fréquente : exiger « la conformité OWASP Top 10 » dans un contrat. Le Top 10 n'est pas vérifiable ; exiger **ASVS niveau N** (et MASVS pour le mobile).

## 2. OWASP Top 10:2025 (`top10`)

Huitième édition, fondée sur l'analyse de plus de 175 000 CVE et 589 CWE. Deux déplacements majeurs : la chaîne d'approvisionnement élargie (A03) et une nouvelle catégorie sur les conditions exceptionnelles et l'échec ouvert (A10).

| ID | Catégorie | Évolution vs 2021 | Remédiations prioritaires | Axes |
|---|---|---|---|---|
| A01:2025 | Broken Access Control | Reste n° 1 ; absorbe le SSRF ; couvre BOLA et BFLA | Vérification centralisée côté serveur, refus par défaut, contrôle de propriété d'objet, liste blanche d'URL sortantes, blocage IMDS | 3, 1 |
| A02:2025 | Security Misconfiguration | Du n° 5 au n° 2 | Scan IaC en CI, durcissement CIS, suppression des réglages par défaut, vérification continue des en-têtes | 2, 5 |
| A03:2025 | Software Supply Chain Failures | Catégorie élargie (ex-A06) ; scores d'exploitabilité et d'impact les plus élevés | SBOM, provenance SLSA signée, analyse comportementale à l'installation, durcissement CI/CD | 4 |
| A04:2025 | Cryptographic Failures | Du n° 2 au n° 4 | TLS 1.3, AES-256-GCM, enveloppe KMS/HSM, rotation, pas de crypto maison | 6 |
| A05:2025 | Injection | Du n° 3 au n° 5 ; plus grand volume de CVE | Requêtes paramétrées, encodage contextuel, Trusted Types, CSP stricte | 4, 2 |
| A06:2025 | Insecure Design | Du n° 4 au n° 6 | Modélisation des menaces, patrons sûrs, cas d'abus | 4 |
| A07:2025 | Authentication Failures | Stable (renommée) | Passkeys/FIDO2, MFA résistante au phishing, OAuth 2.1 + OIDC, invalidation serveur des sessions | 3 |
| A08:2025 | Software or Data Integrity Failures | Stable | Signatures des artefacts et mises à jour, SRI, pas de désérialisation non fiable | 4, 2 |
| A09:2025 | Security Logging and Alerting Failures | Renommée : alerter, pas seulement journaliser | Journaux inviolables, alertes actionnables adossées à des playbooks testés | 7 |
| A10:2025 | Mishandling of Exceptional Conditions | Nouvelle | Échec fermé, messages génériques, tests d'injection de fautes et de concurrence | 2 |

## 3. OWASP ASVS 5.0 (`asvs`)

Publié le 30 mai 2025 : environ 345 exigences testables réparties en 17 chapitres. Trois niveaux **cumulatifs** fondés sur la réduction réelle du risque (et non plus sur ce qu'un test boîte noire peut observer) :
- **L1** (≈ 70 exigences) : socle universel ;
- **L2** (≈ 183 de plus, ≈ 253 au total) : la majorité des applications qui manipulent des données sensibles ;
- **L3** (≈ 92 de plus, ≈ 345 au total) : systèmes critiques (finance, santé…).

La numérotation a été entièrement refaite : tout cahier des charges ou rapport citant des identifiants 4.0.3 doit être actualisé.

| Chapitre ASVS 5.0 | Axes / fichiers |
|---|---|
| V1 Encodage et assainissement | Axe 4 §2, `cibles/web.md` §3 |
| V2 Validation et logique métier | Axe 4 §2, `cibles/api.md` §4, §6 |
| V3 Sécurité du frontend web | Axe 2, `cibles/web.md` |
| V4 API et services web | `cibles/api.md` |
| V5 Gestion des fichiers | `cibles/web.md` §9 |
| V6 Authentification | Axe 3 §2–§4 |
| V7 Gestion des sessions | Axe 3 §5 |
| V8 Autorisation | Axe 3 §8–§9, `cibles/api.md` §3–§5 |
| V9 Jetons autonomes (JWT…) | Axe 3 §7 |
| V10 OAuth et OIDC | Axe 3 §6 |
| V11 Cryptographie | Axe 6 §5–§6 |
| V12 Communications sécurisées | Axe 6 §2 |
| V13 Configuration | Axes 2 §2, 5 |
| V14 Protection des données | Axe 6 |
| V15 Codage sécurisé et architecture | Axe 4 |
| V16 Journalisation de sécurité et gestion des erreurs | Axe 7 §2, axe 2 §3 |
| V17 WebRTC | Hors périmètre détaillé du skill (appliquer ASVS directement) |

Usage en `--referentiel asvs` : pour chaque constat, indiquer le chapitre (et l'exigence si l'agent a accès au texte ASVS — ne pas inventer de numéros d'exigence) et le niveau qui l'exige.

## 4. OWASP API Security Top 10 2023 (`api-top10`)

| ID | Risque | Fichier |
|---|---|---|
| API1 | Broken Object Level Authorization (BOLA) | `cibles/api.md` §3 |
| API2 | Broken Authentication | `cibles/api.md` §2, axe 3 |
| API3 | Broken Object Property Level Authorization (BOPLA) | `cibles/api.md` §4 |
| API4 | Unrestricted Resource Consumption | `cibles/api.md` §6, axe 1 §5 |
| API5 | Broken Function Level Authorization (BFLA) | `cibles/api.md` §5 |
| API6 | Unrestricted Access to Sensitive Business Flows | `cibles/api.md` §6 |
| API7 | Server Side Request Forgery | `cibles/api.md` §7, axe 1 §7 |
| API8 | Security Misconfiguration | `cibles/api.md` §8 |
| API9 | Improper Inventory Management | `cibles/api.md` §1 |
| API10 | Unsafe Consumption of APIs | `cibles/api.md` §7 |

## 5. OWASP MASVS v2 / MASWE / MASTG (`masvs`)

- **MASVS v2** : 24 contrôles en 8 catégories — STORAGE (1–2), CRYPTO (1–2), AUTH (1–3), NETWORK (1–2), PLATFORM (1–3), CODE (1–4), RESILIENCE (1–4), PRIVACY (1–4).
- **Profils** : L1, L2, R (résilience), P (vie privée) ; la recherche source mentionne aussi un profil pour le portefeuille d'identité numérique européen (EUDIW).
- **MASWE** : catalogue de faiblesses mobiles ; **MASTG** : tests atomiques iOS/Android (la recherche source cite MASWE v1.0.0 et MASTG v2.0.0 publiés en 2026 — vérifier).
- Correspondance : `cibles/mobile.md` (sections organisées par catégorie MASVS).

## 6. OWASP Top 10 LLM et Agentic (`llm-top10`, `agentic`)

Top 10 for LLM Applications, édition 2025 :

| ID | Risque | Section de `cibles/ia.md` |
|---|---|---|
| LLM01 | Prompt Injection | §3 |
| LLM02 | Sensitive Information Disclosure | §10 |
| LLM03 | Supply Chain | §13 |
| LLM04 | Data and Model Poisoning | §9, §13 |
| LLM05 | Improper Output Handling | §4 |
| LLM06 | Excessive Agency | §5 |
| LLM07 | System Prompt Leakage | §10 |
| LLM08 | Vector and Embedding Weaknesses | §9 |
| LLM09 | Misinformation | §14 |
| LLM10 | Unbounded Consumption | §12 |

La recherche source indique une mise à jour d'août 2026 (Prompt Injection incluant les attaques cross-modales, Excessive Agency en hausse, System Prompt Leakage renommé « Hidden Context Exposure ») : vérifier les identifiants de l'édition en vigueur avant de les citer.

Top 10 for Agentic Applications (ASI01–ASI10, publié fin 2025 ; intitulés à vérifier) : détournement d'objectif de l'agent, usage abusif et exploitation des outils, abus d'identité et de privilèges, vulnérabilités de la chaîne d'approvisionnement agentique, exécution de code inattendue, empoisonnement de la mémoire et du contexte, communication inter-agents non sécurisée, défaillances en cascade, exploitation de la confiance humaine, agents voyous. Correspondance : `cibles/ia.md` §5–§8, §11.

## 7. OWASP SAMM (`samm`) et NIST SSDF (`ssdf`)

**OWASP SAMM** : 5 fonctions métier, 15 pratiques, chaque pratique notée de 0 à 3 sur deux axes (30 « streams »). Permet une feuille de route mesurable sans viser le maximum partout.

| Fonction | Pratiques | Axes |
|---|---|---|
| Governance | Strategy & Metrics, Policy & Compliance, Education & Guidance | 7 |
| Design | Threat Assessment, Security Requirements, Secure Architecture | 4, `methodes/modelisation-menaces.md` |
| Implementation | Secure Build, Secure Deployment, Defect Management | 4, 5 |
| Verification | Architecture Assessment, Requirements-driven Testing, Security Testing | 4, `methodes/tests-offensifs.md` |
| Operations | Incident Management, Environment Management, Operational Management | 5, 7 |

**NIST SSDF (SP 800-218)** — 4 groupes de pratiques, référence des attestations de développement sécurisé exigées par les acheteurs publics américains ; profil SP 800-218A pour l'IA générative ; une révision 1.2 était en projet fin 2025 :
- **PO** — Prepare the Organization (rôles, exigences, outillage, critères) ;
- **PS** — Protect the Software (protection du code, intégrité des releases, archivage) ;
- **PW** — Produce Well-Secured Software (conception, modélisation des menaces, réutilisation sûre, revue, tests, configuration par défaut sûre) ;
- **RV** — Respond to Vulnerabilities (identification, analyse, correction, analyse de cause racine).
Correspondance principale : axe 4 (PO/PS/PW) et axe 7 + `methodes/priorisation-vulnerabilites.md` (RV).

## 8. NIST CSF 2.0, CIS Controls, ISO 27001 (`csf`, `cis`, `iso27001`)

Voir `conformite/cadres-volontaires.md` (fonctions CSF, 18 contrôles CIS avec correspondance aux axes, mesures de l'Annexe A ISO 27001 liées au skill).

## 9. MITRE ATT&CK, ATLAS, CWE, CAPEC

- **MITRE ATT&CK** : tactiques et techniques des attaquants ; sert à cartographier la couverture de détection (axe 7 §4) et à concevoir purple team et BAS.
- **MITRE ATLAS** : équivalent pour les systèmes d'IA (`cibles/ia.md` §15).
- **CWE** : classe de faiblesse d'un constat (ex. CWE-639 pour une autorisation contournée par clé contrôlée par l'utilisateur, CWE-79 XSS, CWE-89 injection SQL) ; CWE Top 25 pour prioriser la revue de code.
- **CAPEC** : catalogue de schémas d'attaque, utile pour imaginer des scénarios en modélisation des menaces.

## 10. Contexte des menaces 2026 (pour justifier les priorités)

Chiffres issus de la recherche source (rapports publiés en 2026 ; utiles pour argumenter auprès d'une direction, à citer avec leur source) :
- Verizon DBIR 2026 (plus de 22 000 violations confirmées) : l'**exploitation de vulnérabilités** devient le premier vecteur d'accès initial (31 %), devant l'abus d'identifiants (13 %) ; facteur humain dans 62 % des violations ; rançongiciel dans 48 % ; compromissions via des **tiers** dans près de la moitié des violations, en forte hausse.
- Identifiants volés impliqués dans environ 39 % des violations ; une large majorité des victimes de rançongiciel avaient subi auparavant une fuite par infostealer.
- IBM Cost of a Data Breach 2026 : coût moyen mondial d'une violation d'environ 5 M$ ; l'usage étendu de l'IA et de l'automatisation en défense raccourcit nettement le cycle de vie d'une violation.
- Attaques DDoS hyper-volumétriques au-delà de 30 Tbps (Cloudflare).
- Seule une minorité des failles KEV a été intégralement corrigée dans l'année ; corriger la moitié des erreurs de permissions et mots de passe faibles prend des mois.
Enseignement : peu d'attaques réellement nouvelles, mais un écart croissant entre l'automatisation offensive et la lenteur défensive — chaque strate doit contenir l'impact quand la précédente cède.

## 11. Comment citer dans un livrable

Format recommandé pour chaque constat ou exigence :

```
[C-07] BOLA sur GET /api/factures/{id}
Référentiels : OWASP A01:2025 · API1:2023 · ASVS 5.0 V8 (L1) · CWE-639
Axe : 3 (identité et accès) · Cible : api · Palier requis : 1
```

- Ne citer un numéro d'exigence précis (ASVS, MASVS, PCI DSS) que si l'agent dispose du texte ou d'une source fiable ; sinon citer le chapitre ou la catégorie.
- Si `--referentiel` est fourni, **toutes** les sorties sont rattachées à ce référentiel en premier (et aux autres si utile).
