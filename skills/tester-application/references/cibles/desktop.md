# Cible `desktop` — logiciels installés (natif, Electron, Tauri, .NET, Java)

> Les logiciels installés sur Windows, macOS et Linux doivent être validés sur leur intégration au système **et** sur leur cycle de vie de distribution : installation, mises à jour, rollback, désinstallation. Ils relèvent souvent du Cyber Resilience Act.

## 1. Où se trouvent les risques

- Intégration OS : système de fichiers, registre Windows, associations de fichiers, barre système, multi-écrans, permissions, interférences antivirus.
- Distribution : installation silencieuse en entreprise, mises à jour automatiques (y compris saut de versions et connexions limitées), rollback automatique après échec ou crash au premier lancement, préservation des données, désinstallation propre.
- Signature et chaîne de confiance (Gatekeeper, SmartScreen).
- Sous-processus et bacs à sable.

## 2. Modèle de portefeuille recommandé

**Pyramide** pour la logique + tests d'intégration OS ciblés + une matrice d'installation/mise à jour sur machines vierges.

## 3. Types et outils

| Type | Outils |
|---|---|
| `unitaire` / `integration` | runner de la stack (JUnit, xUnit, Vitest, `cargo test`) |
| `e2e` | Playwright (Electron), WebdriverIO, tauri-driver (WebDriver), WinAppDriver / FlaUI (.NET), TestFX (JavaFX), AssertJ Swing |
| Installation et mises à jour | machines virtuelles vierges par OS (images de référence), scripts d'installation silencieuse, tests de saut de versions |
| `visuel` | captures par OS et par thème |
| `securite` | signature vérifiée, SBOM, mises à jour signées, bacs à sable |

## 4. Points spécifiques

- **Choix du framework et périmètre QA** : Electron embarque Chromium et Node.js (binaire minimal ~120 à 250 Mo) → rendu homogène, matrice UI réduite ; Tauri (cœur Rust + webview système, ~4 Mo) → meilleure empreinte et sécurité par défaut, mais **trois moteurs à tester** : WebView2 (Windows), WKWebView (macOS), WebKitGTK (Linux).
- **Valider chaque release sur une machine vierge** (sans certificat local) :
  - macOS : signature Developer ID avec Hardened Runtime, notarisation (`xcrun notarytool`), stapling pour la validation hors ligne par Gatekeeper ;
  - Windows : Azure Artifact Signing (ex-Trusted Signing, service HSM géré) pour éviter les alertes SmartScreen.
- **Mises à jour** : version N-2 → N, mise à jour interrompue, connexion limitée, échec d'installation → rollback, crash au premier lancement → rollback, données utilisateur préservées.
- **Bacs à sable des sous-processus** : Landlock, seccomp-bpf, cgroups v2 (Linux) ; Seatbelt / App Sandbox (macOS) ; AppContainer (Windows) — tester qu'un sous-processus ne peut pas sortir de son périmètre.
- **CRA** : un client lourd livré dans l'UE et son backend entrent dans le champ (`conformite.md` §4).

## 5. Dosage

- Startup : unitaires + E2E des fonctions clés + vérification de signature sur machine vierge à chaque release.
- Scale-up : + matrice OS automatisée, tests de mise à jour et de rollback.
- Régulé / CRA : + SBOM, gestion des vulnérabilités pendant la durée de support, preuves archivées.
