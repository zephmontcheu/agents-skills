# Cible `embarque` — systèmes embarqués, IoT et logiciels critiques

> Automobile (ISO 26262), avionique (DO-178C), médical (IEC 62304), industriel (IEC 61508), IoT. Les tests s'enchaînent par paliers de fidélité matérielle croissante, sous des exigences normatives de couverture et de traçabilité.

## 1. Où se trouvent les risques

- Temps réel, arithmétique en virgule fixe, débordements, mémoire.
- Interactions matériel/logiciel : capteurs, bus (CAN, LIN, SPI, I2C), coupures d'alimentation.
- Sûreté de fonctionnement : états dangereux, modes dégradés.
- Mises à jour sur le terrain (OTA), sécurité des interfaces et protocoles.

## 2. Paliers de test

1. **Unitaires sur hôte** : GoogleTest, Unity/Ceedling, CppUTest ; logique isolée du matériel (couche d'abstraction).
2. **SIL** (Software-in-the-Loop) : la logique contre un modèle simulé de l'environnement.
3. **PIL** (Processor-in-the-Loop) : exécution sur le processeur cible ou un émulateur (QEMU, Renode) ; vérifie temps réel et virgule fixe.
4. **HIL** (Hardware-in-the-Loop) : calculateur réel face à un simulateur d'environnement, avec injection de pannes matérielles, coupures électriques, pertes de bus.
5. **Tests de fin de ligne** (End-of-Line) en production.

## 3. Exigences normatives (exemple DO-178C)

- Rigueur selon le niveau DAL A à E ; en **DAL A** (catastrophique, ≤ 10⁻⁹, 71 objectifs) : couverture **MC/DC**, traçabilité bidirectionnelle exigences ↔ code ↔ tests, indépendance des revues, qualification des outils de test (DO-330).
- Outils : VectorCAST, LDRA, Parasoft C/C++test, Polyspace ; règles MISRA C/C++.
- Équivalents : ASIL A–D (ISO 26262), classes A–C (IEC 62304), SIL 1–4 (IEC 61508).

## 4. Types prioritaires

| Type | Pourquoi |
|---|---|
| `statique` (MISRA, clang-tidy, Polyspace, `-Werror`) | règles de codage imposées, défauts mémoire |
| `unitaire` + couverture structurelle (branches, MC/DC) | exigé par les normes |
| `fuzzing` (libFuzzer/AFL++ + sanitizers) | protocoles et interfaces exposés |
| `formel` (Frama-C, CBMC, SPARK, Kani pour Rust) | fonctions de sûreté |
| `property-based` | logique numérique, machines à états |
| HIL avec injection de pannes | comportement réel face au matériel |
| `securite` | OTA signé, interfaces, chaîne d'approvisionnement |

## 5. Langages sûrs en mémoire

- Les orientations conjointes CISA/NSA (juin 2025, jalon de feuille de route au 1er janvier 2026) encouragent Rust ou Go.
- Bilan Android (données 2025) : la part des vulnérabilités mémoire est passée de 76 % (2019) à moins de 20 %, avec une densité de vulnérabilités mémoire environ 1 000 fois plus faible en Rust qu'en C/C++, un taux de rollback divisé par 4 et 25 % de temps de revue en moins.
- La sûreté mémoire ne remplace ni le fuzzing, ni l'audit des blocs `unsafe`, ni la surveillance des dépendances (`cargo audit`, RustSec).

## 6. Dosage

Toujours `regule` dès qu'une norme de sûreté s'applique ; pour l'IoT grand public : unitaires sur hôte, fuzzing des interfaces, OTA signé et testé (rollback), CRA.
