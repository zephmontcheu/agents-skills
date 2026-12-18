# Conformité — Cadres volontaires : ISO/IEC 27001, SOC 2, NIST CSF 2.0, CIS Controls

> Valeurs de `--conformite` qui mènent ici : `iso27001`, `soc2`, `nist-csf`, `cis`. Ces cadres ne sont pas imposés par la loi mais par les clients, les assureurs ou la stratégie. Les programmes matures les **superposent** : NIST CSF 2.0 pour piloter le risque, CIS Controls pour l'exécution technique priorisée, ISO/IEC 27001 pour la certification du système de management, SOC 2 Type II pour les clients nord-américains.

## Sommaire
1. Comment les combiner
2. ISO/IEC 27001:2022 (et 27002)
3. SOC 2
4. NIST Cybersecurity Framework 2.0
5. CIS Controls v8.1
6. Autres référentiels utiles
7. Rappel : conformité ≠ sécurité
8. Preuves automatisables par l'agent

---

## 1. Comment les combiner

| Question | Cadre |
|---|---|
| Comment piloter et rendre compte du risque cyber à la direction ? | NIST CSF 2.0 (fonction Govern) |
| Par quoi commencer techniquement, dans quel ordre ? | CIS Controls v8.1 (IG1 → IG2 → IG3) |
| Comment prouver à un client européen qu'on a un système de management de la sécurité ? | ISO/IEC 27001 (certification par un organisme accrédité) |
| Comment prouver à un client nord-américain que les contrôles fonctionnent dans la durée ? | SOC 2 Type II (rapport d'un cabinet CPA) |
| Comment mesurer la maturité du développement sécurisé ? | OWASP SAMM, NIST SSDF (voir `referentiels.md`) |

Un même contrôle technique (ex. MFA résistante au phishing) sert de preuve pour tous : construire une **matrice unique contrôle → exigences** plutôt qu'un projet par cadre.

## 2. ISO/IEC 27001:2022 (et 27002)

- **Système de management (clauses 4 à 10)** : contexte et périmètre, leadership, appréciation et traitement des risques, **déclaration d'applicabilité (SoA)**, objectifs, compétences, documentation, exploitation, surveillance et mesure, audit interne, revue de direction, amélioration continue.
- **Annexe A : 93 mesures** en 4 thèmes — organisationnelles (37), liées aux personnes (8), physiques (14), technologiques (34). La transition depuis la version 2013 s'est achevée le 31 octobre 2025 : les certificats doivent être en version 2022.
- **Cycle** : certification sur 3 ans, audits de surveillance annuels.
- ISO/IEC 27002:2022 détaille la mise en œuvre de chaque mesure ; extensions : 27017 (cloud), 27018 (données personnelles dans le cloud public), 27701 (management de la vie privée).

Mesures de l'Annexe A les plus liées à ce skill :

| Mesure | Sujet | Axe |
|---|---|---|
| 5.7 | Renseignement sur les menaces | Axe 7 |
| 5.15–5.18 | Contrôle d'accès, identités, authentification, droits d'accès | Axe 3 |
| 5.19–5.23 | Fournisseurs, chaîne TIC, services cloud | Axes 4, 7 |
| 5.24–5.28 | Gestion des incidents, collecte de preuves | Axe 7 |
| 5.29–5.30 | Continuité, préparation TIC | Axe 7 §9–§10 |
| 5.34 | Vie privée et données personnelles | `conformite/rgpd.md` |
| 8.2, 8.5 | Accès privilégiés, authentification sécurisée | Axe 3 |
| 8.7 | Protection contre les malwares | Axe 5 |
| 8.8 | Gestion des vulnérabilités techniques | Axe 4, `methodes/priorisation-vulnerabilites.md` |
| 8.9 | Gestion de la configuration | Axes 2, 5 |
| 8.10–8.12 | Suppression d'informations, masquage, prévention des fuites (DLP) | Axe 6 |
| 8.13 | Sauvegarde | Axe 7 §9 |
| 8.15–8.16 | Journalisation, surveillance | Axe 7 §2–§4 |
| 8.20–8.23 | Sécurité réseau, segmentation, filtrage web | Axe 1 |
| 8.24 | Cryptographie | Axe 6 |
| 8.25–8.29 | Cycle de développement sécurisé, exigences, architecture, codage sécurisé, tests | Axe 4 |
| 8.31–8.33 | Séparation des environnements, gestion des changements, données de test | Axes 4, 6 |

## 3. SOC 2

- Rapport d'attestation d'un cabinet CPA selon les **Trust Services Criteria** de l'AICPA : **Sécurité** (critères communs CC1 à CC9, obligatoires), et en option Disponibilité, Intégrité du traitement, Confidentialité, Vie privée.
- **Type I** : conception des contrôles à une date. **Type II** : efficacité opérationnelle sur une **période** (3 à 12 mois) — c'est ce que demandent les clients.
- Pas de liste de contrôles imposée : l'organisation décrit ses contrôles, l'auditeur teste leur fonctionnement → l'automatisation des preuves (§8) réduit fortement le coût.
- Critères communs utiles : CC6 (accès logiques et physiques), CC7 (opérations système : détection, incidents), CC8 (gestion des changements), CC9 (atténuation des risques, fournisseurs).

## 4. NIST Cybersecurity Framework 2.0

- Publié en 2024 ; six fonctions : **Govern (GV)** — nouvelle fonction pivot (contexte, stratégie de gestion des risques, rôles, politiques, supervision, chaîne d'approvisionnement) —, **Identify (ID)**, **Protect (PR)**, **Detect (DE)**, **Respond (RS)**, **Recover (RC)**.
- **Profils** (actuel / cible) pour définir la trajectoire ; **niveaux** (tiers 1 à 4) pour qualifier la rigueur de la gestion des risques.
- Correspondance avec ce skill :

| Fonction CSF | Axes |
|---|---|
| Govern | Axe 7 §11, `paliers.md`, `conformite/*` |
| Identify | Axe 1 §2 (inventaire), axe 6 §1 (données), modèles de menaces |
| Protect | Axes 1 à 6 |
| Detect | Axe 7 §2–§5, axe 5 §8 |
| Respond | Axe 7 §8 |
| Recover | Axe 7 §9–§10 |

## 5. CIS Controls v8.1

18 contrôles et 153 mesures (safeguards), priorisés selon les attaques réelles en **groupes de mise en œuvre** : **IG1** (hygiène de base, ≈ 56 mesures, toute organisation), **IG2** (organisations avec données sensibles et équipe IT), **IG3** (organisations exposées à des attaquants sophistiqués).

| # | Contrôle | Axe |
|---|---|---|
| 1 | Inventaire et contrôle des actifs matériels | Axe 1 §2 |
| 2 | Inventaire et contrôle des actifs logiciels | Axe 4 (SBOM) |
| 3 | Protection des données | Axe 6 |
| 4 | Configuration sécurisée des actifs et logiciels | Axes 2, 5 |
| 5 | Gestion des comptes | Axe 3 §11 |
| 6 | Gestion du contrôle d'accès | Axe 3 |
| 7 | Gestion continue des vulnérabilités | Axe 4, `methodes/priorisation-vulnerabilites.md` |
| 8 | Gestion des journaux d'audit | Axe 7 §2–§3 |
| 9 | Protection de la messagerie et du navigateur | Axe 1 §6 (e-mail) |
| 10 | Défenses contre les malwares | Axe 5 |
| 11 | Récupération des données | Axe 7 §9 |
| 12 | Gestion de l'infrastructure réseau | Axe 1 |
| 13 | Surveillance et défense du réseau | Axes 1, 7 |
| 14 | Sensibilisation et formation | Axe 7 §12 |
| 15 | Gestion des prestataires de services | Axe 7 §11 |
| 16 | Sécurité des applications logicielles | Axes 2, 4, `cibles/*` |
| 17 | Gestion de la réponse aux incidents | Axe 7 §8 |
| 18 | Tests d'intrusion | `methodes/tests-offensifs.md` |

Correspondance avec les paliers du skill : IG1 ≈ palier 1, IG2 ≈ palier 2, IG3 ≈ palier 3.

## 6. Autres référentiels utiles

- **BSI IT-Grundschutz** (Allemagne) et **BSI C5** (catalogue de critères pour les services cloud, souvent exigé par les clients allemands du secteur public et de la santé).
- **Guides ANSSI** (France) : hygiène informatique, recommandations de sécurité pour les architectures web, Kubernetes, TLS, journalisation ; qualification **SecNumCloud** pour l'hébergement cloud de confiance.
- **TISAX** (automobile), **HDS** (hébergement de données de santé en France), **ENS** (Espagne).
- **CSA Cloud Controls Matrix** et questionnaire CAIQ pour les fournisseurs cloud.

## 7. Rappel : conformité ≠ sécurité

Un contrôle vérifié une fois par an se dégrade silencieusement au fil des mises en production. L'agent privilégie :
- des contrôles **techniques et automatisés** (CI, admission, CSPM) plutôt que déclaratifs ;
- une **vérification continue** (tests automatisés, BAS) ;
- une **validation offensive** (pentests, purple team) qui prouve que les contrôles arrêtent réellement des attaques.

## 8. Preuves automatisables par l'agent

- Export des règles de protection de branche, des portes CI et de leurs résultats par release (gestion des changements, SDLC).
- Rapports CSPM/IaC (configuration sécurisée), inventaires d'actifs et SBOM.
- Liste des comptes et revues d'accès (exports IdP), couverture MFA/passkeys.
- Journaux de restauration de sauvegarde chronométrés.
- Tickets de vulnérabilités avec délais de correction par gravité.
- Rapports de pentest et suivi des correctifs.
- Plateformes d'automatisation de la conformité (Vanta, Drata, Secureframe, etc.) ou scripts maison qui collectent ces preuves en continu.
