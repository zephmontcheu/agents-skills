# Fondations normatives et vocabulaire

> À lire quand il faut argumenter une stratégie (pourquoi ce test, pourquoi maintenant), parler le langage d'un auditeur ou structurer une stratégie de test documentée.

## Sommaire
1. ISO/IEC 25010:2023 — les neuf caractéristiques de qualité produit
2. ISO/IEC/IEEE 29119 — le processus de test
3. ISTQB et OWASP SAMM
4. Vérification vs validation
5. Boucle fermée : de l'incident au test
6. Glossaire minimal

---

## 1. ISO/IEC 25010:2023 — qualité produit

Neuf caractéristiques, chacune reliée aux types de tests qui la démontrent :

| Caractéristique | Ce qu'elle demande | Types de tests |
|---|---|---|
| Adéquation fonctionnelle | Fait ce qu'il faut, correctement | unitaire, intégration, API, E2E, UAT, property-based |
| Efficacité en performance | Temps de réponse, ressources, capacité | performance, profilage continu |
| Compatibilité | Coexistence et interopérabilité | contrats, cross-browser, matrice d'appareils |
| Capacité d'interaction (ex-utilisabilité) | Apprentissage, accessibilité, protection contre l'erreur | utilisabilité, accessibilité, i18n |
| Fiabilité | Disponibilité, tolérance aux pannes, récupérabilité | chaos, restauration, soak, déploiement progressif |
| Sécurité | Confidentialité, intégrité, authenticité, traçabilité | sécurité (SAST/DAST/SCA), API (autorisation), fuzzing |
| Maintenabilité | Modularité, testabilité, modifiabilité | analyse statique, mutation, tests d'architecture (ArchUnit) |
| Flexibilité (ex-portabilité) | Adaptabilité, installabilité, scalabilité | tests d'installation/mise à jour, scalabilité |
| Sûreté (ajoutée en 2023) | Éviter les états dangereux | vérification formelle, HIL, MC/DC, tests d'injection de pannes |

Compléments : ISO/IEC 25012 (qualité des données), ISO/IEC 25019:2023 (qualité en usage).

## 2. ISO/IEC/IEEE 29119 — le processus de test

- Partie 1 (2022) : concepts et définitions.
- Partie 2 (2021) : processus organisationnels, de gestion et dynamiques.
- Partie 3 (2021) : documentation (stratégie, plan, rapports).
- Partie 4 (2021) : techniques de conception (voir `conception-et-methodes.md`).
- Partie 5 (2024) : tests pilotés par mots-clés.
- TR 29119-6 (agile, 2021), TR 29119-11 (systèmes à base d'IA, 2020), projet de partie 8 (Model-Based Testing).

## 3. ISTQB et OWASP SAMM

- **ISTQB CTFL v4.0.1** (septembre 2024) : vocabulaire de référence (niveaux, types, techniques).
- **OWASP SAMM** : modèle de maturité sécurité (5 fonctions, 15 pratiques, 30 flux, 3 niveaux) ; sa fonction Vérification couvre les tests de sécurité.

## 4. Vérification vs validation

- **Vérification** : « le logiciel respecte-t-il sa spécification ? » (unitaire, intégration, contrats, statique).
- **Validation** : « répond-il au besoin réel dans son contexte ? » (UAT, utilisabilité, A/B, observation en production).
Une implémentation irréprochable d'exigences ambiguës échoue quand même sur le terrain : une stratégie complète contient les deux.

## 5. Boucle fermée : de l'incident au test

Chaque incident, anomalie de profilage ou dérive détectée en production doit engendrer en amont :
1. un test de non-régression qui reproduit le défaut ;
2. si la classe de défaut peut revenir ailleurs, une règle d'analyse statique (Semgrep, Error Prone, ESLint) ou une porte de qualité ;
3. si la détection a tardé, une sonde synthétique ou une alerte SLO.

## 6. Glossaire minimal

- **SUT** : système sous test. **Doublure** : stub (réponses préparées), mock (vérifie des appels), fake (implémentation simplifiée), spy.
- **Oracle** : ce qui dit si le résultat est correct (valeur attendue, invariant, spec, autre implémentation).
- **Test instable (flaky)** : résultat non déterministe à code égal.
- **Shift-Left / Shift-Right** : tester plus tôt / valider en production.
- **SLI/SLO** : indicateur de niveau de service / objectif chiffré ; **budget d'erreur** : 100 % − SLO.
- **Rayon d'impact (blast radius)** : part des utilisateurs touchés si le changement est mauvais.
