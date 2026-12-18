# Conformité : les tests qu'exigent les textes (`--conformite`)

> Ce fichier traduit des obligations réglementaires et normatives en **tests et preuves**. Ce n'est pas un avis juridique. Les dates et versions viennent d'un rapport de recherche de décembre 2026 : quand une échéance conditionne une décision, la vérifier à la source officielle. Pour la sécurité, le skill `securiser-application` détaille les mesures ; ici on ne garde que ce qui se teste.

## Sommaire
1. Accessibilité : EAA, RGAA, EN 301 549, BFSG
2. RGPD et données de test
3. PCI DSS v4.0.1
4. Cyber Resilience Act (CRA)
5. NIS2
6. DORA
7. Logiciels critiques : DO-178C, ISO 26262, IEC 62304, IEC 61508
8. Normes de test et de qualité : ISO/IEC 25010, ISO/IEC/IEEE 29119
9. Certificats TLS et post-quantique

---

## 1. Accessibilité (`eaa`, `rgaa`, `en301549`, `bfsg`)

- **European Accessibility Act** : applicable depuis le 28 juin 2025 aux produits et services numériques privés commercialisés dans l'UE (e-commerce, banque, transport, télécoms, livres numériques). Transposé en Allemagne par le BFSG.
- **RGAA** (France, décret 2023-931) : 106 critères ; déclaration publique obligatoire : conforme (100 %), partiellement (≥ 50 %), non conforme (< 50 %).
- **EN 301 549** : v4.1.1 publiée par l'ETSI le 2 septembre 2026, alignée sur WCAG 2.2 AA (ISO/IEC 40500:2025) ; la v3.2.1 (WCAG 2.1 AA) reste citée au Journal officiel de l'UE.
- **Tests exigés** : axe-core automatisé en CI (sans s'en contenter, ~30–40 % des défauts) + audit manuel au clavier et aux lecteurs d'écran (NVDA, JAWS, VoiceOver) + grille RGAA si France → `types/14-accessibilite.md`.
- **Preuve** : rapports d'audit datés, déclaration d'accessibilité, résultats CI archivés.

## 2. RGPD (`rgpd`, `gdpr`)

- Copier une base de production brute en recette ou staging est une non-conformité majeure (contrôles plus faibles hors production).
- **Pseudonymisé = encore des données personnelles** (art. 4(5)) ; **anonymisé** (irréversible, résistant à l'individualisation, la corrélation et l'inférence, avis G29 05/2014) et **synthétique** sortent du périmètre ; les autorités (BfDI, AEPD) recommandent le synthétique.
- **Tests exigés** : contrôle automatisé qu'aucune donnée réelle n'est présente dans les fixtures et environnements de test ; audit post-masquage des champs libres et des logs → `types/18-donnees-de-test.md`.
- Considérer LINDDUN dans la modélisation des menaces si des données personnelles circulent.

## 3. PCI DSS v4.0.1 (`pci-dss`, `pci`)

- **6.4.3 et 11.6.1** (obligatoires depuis le 31 mars 2025) : inventaire justifié, autorisation et intégrité (SRI/CSP) des scripts de la page de paiement ; détection des modifications non autorisées des scripts et en-têtes HTTP tels que reçus par le navigateur, au moins tous les 7 jours.
  → Test : E2E ou sonde synthétique qui charge la page de paiement, liste les scripts et en-têtes reçus et compare à l'inventaire approuvé ; alerte en cas d'écart.
- **11.4** : test d'intrusion annuel et après tout changement significatif, interne et externe.
- **6.2.4 / 6.3** : pratiques de développement sécurisé, revue de code, gestion des vulnérabilités → SAST/SCA en porte.

## 4. Cyber Resilience Act (`cra`)

- S'applique aux produits comportant des éléments numériques ; un client lourd, une application mobile, un plugin, un conteneur ou un agent livré chez l'utilisateur (et son backend de traitement à distance) tombe dans le champ, d'après les orientations de la Commission de novembre 2026 ; un pur SaaS relève plutôt de NIS2.
- Obligations de notification depuis septembre 2026 ; obligations complètes en décembre 2027 ; amendes jusqu'à 15 M€ ou 2,5 % du CA mondial.
- **Tests et preuves** : SBOM généré au build (CycloneDX ou SPDX ; spécification BSI TR-03183-2), gestion des vulnérabilités tout au long du support, absence de vulnérabilités exploitables connues à la mise sur le marché (SCA + priorisation KEV/EPSS), tests de mise à jour sécurisée (signature, rollback) → `types/17-securite.md`, `cibles/desktop.md`, `cibles/mobile.md`.

## 5. NIS2 (`nis2`)

- Entités essentielles et importantes (amendes jusqu'à 10 M€ ou 2 %, 7 M€ ou 1,4 %).
- **Tests attendus** : politiques d'évaluation de l'efficacité des mesures (tests réguliers), continuité d'activité (tests de sauvegarde et de reprise), gestion des incidents (exercices) → `types/23-chaos-resilience.md`, `types/22-observabilite-production.md`.

## 6. DORA (`dora`)

- Finance : programme de tests de résilience opérationnelle numérique ; **TLPT** (test de pénétration fondé sur la menace, type red team) tous les 3 ans pour les entités désignées.
- **Tests attendus** : tests de vulnérabilité, scénarios, tests de performance, tests de bout en bout, revues de code source, exercices de bascule et de reprise documentés → `types/17-securite.md`, `types/23-chaos-resilience.md`, `types/13-performance.md`.

## 7. Logiciels critiques (`do-178c`, `iso-26262`, `iec-62304`, `iec-61508`)

- **DO-178C** (avionique) : rigueur selon DAL A à E ; en DAL A (catastrophique, ≤ 10⁻⁹, 71 objectifs) : couverture MC/DC, traçabilité bidirectionnelle exigences ↔ code ↔ tests, indépendance des revues, qualification des outils (DO-330).
- **ISO 26262** (automobile, ASIL A–D), **IEC 62304** (logiciel de dispositif médical, classes A–C), **IEC 61508** (industriel, SIL 1–4).
- **Tests** : unitaires sur hôte, SIL → PIL → HIL, tests de fin de ligne ; règles MISRA C/C++ ; outils VectorCAST, LDRA, Parasoft C/C++test, Polyspace → `cibles/embarque.md`.

## 8. Normes de test et de qualité (`iso-25010`, `iso-29119`)

- Structurer la stratégie par caractéristique ISO 25010 et documenter selon ISO 29119-3 → `strategie/fondations.md`.

## 9. Certificats TLS et post-quantique

- Validité maximale des certificats TLS publics (scrutin CA/B Forum SC-081v3) : 200 jours depuis le 15 mars 2026, 100 jours au 15 mars 2027, 47 jours au 15 mars 2029 (réutilisation de validation de domaine plafonnée à 10 jours).
  → Test : surveillance externe des certificats réellement servis, exercice de remplacement massif → `types/23-chaos-resilience.md`.
- NIST IR 8547 (version finale d'octobre 2026, d'après le rapport) : dépréciation après 2030 des tailles de clés asymétriques classiques, interdiction après 2035.
  → Tests d'interopérabilité TLS hybride (X25519MLKEM768) et inventaire cryptographique (CBOM).
