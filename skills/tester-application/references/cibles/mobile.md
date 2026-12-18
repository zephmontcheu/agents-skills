# Cible `mobile` — iOS, Android, React Native, Flutter

> Les applications mobiles cumulent fragmentation matérielle, réseaux intermittents et exécution du binaire sur un appareil potentiellement compromis. Et **aucune mise à jour ne peut être annulée** sur les téléphones des utilisateurs.

## 1. Où se trouvent les risques

- Fragmentation : versions d'OS, tailles d'écran, constructeurs, permissions.
- Fonctions matérielles : Secure Enclave / Android Keystore, biométrie, notifications push, deep links, caméra, démarrage à froid.
- Réseau : hors ligne, réseau lent, reprise, synchronisation.
- Sécurité côté client : stockage des jetons, attestation d'intégrité, épinglage de certificats.
- Anciennes versions encore installées qui appellent l'API (contrats).

## 2. Modèle de portefeuille recommandé

**Pyramide** pour la logique (view models, use cases, stores) + tests de composants/écrans + quelques parcours natifs sur appareils réels.

## 3. Types et outils

| Type | Outils |
|---|---|
| `unitaire` | XCTest / Swift Testing (iOS), JUnit + Robolectric (Android), `flutter_test`, Jest (React Native) |
| Composants / écrans | Compose UI tests, XCUITest ciblés, widget tests Flutter, React Native Testing Library |
| `e2e` | **XCUITest** (iOS natif) et **Espresso** (Android natif) pour la synchronisation avec le thread UI ; **Detox** (React Native) ; **Patrol** (Flutter) ; **Appium 2.x/3.x** ou **Maestro** (flux YAML tolérants à l'instabilité) en multiplateforme |
| `visuel` | Paparazzi, Roborazzi (Android), swift-snapshot-testing (iOS), golden tests (Flutter) |
| `accessibilite` | Espresso `AccessibilityChecks`, Accessibility Scanner, Accessibility Inspector ; VoiceOver et TalkBack manuels |
| `contrats` | Pact consommateur côté app (garder les pactes des versions encore en circulation) |
| `securite` | OWASP MAS : MASVS v2.1.0 (8 groupes, 24 contrôles dont Privacy et Resilience), MASWE (78 faiblesses), MASTG v2.0.0 (294 tests atomiques) ; profils combinables (ex. L2 + R + P pour une app bancaire) ; MobSF pour l'analyse statique/dynamique |
| `deploiement` | App Store Phased Releases, Google Play Staged Rollouts, feature flags |
| `observabilite` | crash reporting (Crashlytics, Sentry), métriques de démarrage, ANR |

## 4. Points spécifiques

- **Émulateurs + appareils réels** : les fermes d'appareils physiques sont indispensables pour l'enclave matérielle, la biométrie, les push, les deep links et les démarrages à froid.
- **Biométrie** : vérifier qu'elle est liée cryptographiquement à une clé matérielle et non à un simple booléen (contournable par Frida).
- **Stockage** : aucun jeton dans SharedPreferences ou NSUserDefaults ; Keychain / Keystore.
- **Deep links** : validation stricte des paramètres ; App Links / Universal Links vérifiés.
- **Attestation** : Play Integrity API et App Attest vérifiés **côté serveur avec nonce** ; App Attest prouve l'authenticité de l'app et de l'appareil, pas l'intégrité de l'OS.
- **Épinglage de certificats** : peser le risque d'indisponibilité lors des rotations (certificats de plus en plus courts) ; Certificate Transparency comme complément.
- **Réseau** : tests en mode avion, réseau lent (profils de throttling), reprise de synchronisation.
- **Montées de version** : migration des données locales d'une version N-1 à N testée.

## 5. Dosage

- Startup : unitaires + 3 à 5 parcours Maestro/Detox/Patrol, crash reporting, déploiement par paliers.
- Scale-up : + ferme d'appareils, tests visuels, Pact, MASVS L1/L2.
- Régulé (banque, santé) : MASVS L2 + R + P, attestation serveur, pentest mobile.
