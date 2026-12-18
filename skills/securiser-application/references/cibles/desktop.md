# Cible — Logiciel desktop et binaire distribué

> Périmètre : clients lourds et utilitaires Windows / macOS / Linux (C, C++, Rust, Go, .NET, Java, Qt, Swift), applications Electron et Tauri, outils en ligne de commande distribués, agents installés sur les postes, progiciels livrés aux clients, installeurs et mécanismes de mise à jour.
> Référentiels : ASVS 5.0 (exigences applicables), CWE Top 25, OpenSSF Compiler Options Hardening Guide, exigences CA/B Forum sur la signature de code, CRA (produits avec éléments numériques, voir `conformite/cra.md`).
> Lire avec : axe 2 §8 (signature, notarisation), axe 4 (langages sûrs en mémoire, durcissement de compilation, chaîne logicielle), axe 5 §3 (bac à sable de processus). Deux lignes de défense structurent ce domaine : **prouver l'éditeur et l'intégrité** (signature, notarisation, mises à jour signées) et **confiner le processus** (sandbox de l'OS) pour qu'une faille ne compromette pas le poste.

## Sommaire
1. Modèle de menaces du logiciel distribué
2. Signature de code et notarisation par plateforme
3. Mises à jour sécurisées
4. Installation, services et permissions sur le poste
5. Durcissement du binaire natif
6. Confinement à l'exécution (sandbox OS)
7. Electron
8. Tauri
9. Secrets locaux et stockage
10. IPC, serveurs locaux et gestionnaires d'URL
11. Traitement de fichiers non fiables, plugins et extensions
12. Authentification, licences et télémétrie
13. Synthèse par axe pour le desktop
14. Vérification et outillage
15. Checklist desktop par palier

---

## 1. Modèle de menaces du logiciel distribué

- **Binaire falsifié ou usurpé** (faux installeur, mise à jour détournée, compromission du pipeline de build ou de la clé de signature).
- **Fichier ou contenu malveillant** ouvert par l'utilisateur (document, projet, image, lien) qui exploite un parseur.
- **Élévation de privilèges locale** via un service mal configuré, un répertoire inscriptible, un chargement de DLL détourné.
- **Autres processus locaux** qui parlent à vos IPC, serveurs localhost ou gestionnaires d'URL.
- **Site web malveillant** qui cible votre serveur local ou votre schéma d'URL depuis le navigateur.
- **Utilisateur qui rétro-ingénierie** (licence, secrets embarqués, API privée).

## 2. Signature de code et notarisation par plateforme

Règles communes :
- **Clés privées de signature dans un HSM** (exigence CA/B Forum pour les certificats de signature de code publics) ; signature depuis le pipeline de release protégé, jamais depuis un poste de développeur.
- **Horodatage RFC 3161** à chaque signature : la signature reste valide après l'expiration du certificat (validité maximale des certificats de signature de code : 460 jours depuis le 1er mars 2026, d'où des renouvellements plus fréquents).
- Signer **tous** les exécutables et bibliothèques livrés (EXE, DLL, MSI, MSIX, scripts PowerShell, pilotes), pas seulement l'installeur.

**Windows** :
- Authenticode SHA-256 avec horodatage : `signtool sign /fd SHA256 /tr <url-tsa> /td SHA256 /dlib <bibliothèque du service de signature> app.exe`.
- Services de signature à clés en HSM cloud (Microsoft Trusted Signing — renommé Artifact Signing —, Azure Key Vault + AzureSignTool, DigiCert KeyLocker, SSL.com eSigner) : suppriment la gestion de jetons physiques et améliorent la réputation SmartScreen.
- MSIX pour une installation propre et une mise à jour intégrée.
- Vérification : `signtool verify /pa /v /all app.exe`.

**macOS** (distribution hors Mac App Store) :
```bash
# 1. Signer avec Developer ID + Hardened Runtime + horodatage, entitlements minimaux
codesign --force --options runtime --timestamp \
  --entitlements app.entitlements --sign "Developer ID Application: Ma Société (TEAMID)" MonApp.app
# 2. Notariser (analyse automatisée Apple)
ditto -c -k --keepParent MonApp.app MonApp.zip
xcrun notarytool submit MonApp.zip --keychain-profile "notary" --wait
# 3. Agrafer le ticket pour la vérification hors ligne par Gatekeeper
xcrun stapler staple MonApp.app
# Vérifications
codesign --verify --deep --strict --verbose=2 MonApp.app
spctl --assess --type execute --verbose MonApp.app
```
- Entitlements : n'activer `com.apple.security.cs.allow-jit`, `allow-unsigned-executable-memory`, `disable-library-validation`, `allow-dyld-environment-variables` que si indispensable (chacun affaiblit le Hardened Runtime).
- Signer aussi les binaires imbriqués (helpers, frameworks) ; DMG/PKG signés (`productsign` avec Developer ID Installer).

**Linux** :
- Dépôts APT/RPM signés (clé dédiée, `signed-by=` dans la source APT, pas de `apt-key` global) ; paquets RPM signés.
- Flatpak (dépôt signé, sandbox par portails) ou Snap (confinement strict) pour bénéficier d'un confinement.
- AppImage : signature intégrée ou somme de contrôle signée publiée.
- Binaires et archives publiés avec signatures Sigstore (`cosign sign-blob`) et provenance SLSA (axe 4 §8) ; sommes SHA-256 publiées sur un canal distinct.

## 3. Mises à jour sécurisées

Le mécanisme de mise à jour est un canal d'exécution de code à distance sur tous vos clients : il doit être aussi solide que la signature elle-même.

À faire :
- **Vérifier la signature cryptographique (ou l'empreinte signée) de la mise à jour avant de remplacer le binaire**, avec une clé publique embarquée dans l'application (pas récupérée depuis le serveur de mise à jour).
- Canal HTTPS avec vérification de certificat (défense en profondeur, pas la défense principale).
- **Protection contre le retour arrière** (rollback) : refuser une version inférieure à l'installée ; métadonnées de version signées et expirantes (protection contre le gel : un attaquant qui rejoue d'anciennes métadonnées pour empêcher les mises à jour).
- S'inspirer du framework **TUF** (The Update Framework) : rôles et clés séparés (racine hors ligne, cibles, horodatage), seuils de signatures, expiration des métadonnées ; bibliothèques : `go-tuf`, `python-tuf`, `tough` (Rust).
- Mise à jour appliquée par un composant au privilège adapté ; fichiers téléchargés dans un répertoire non inscriptible par d'autres utilisateurs ; vérification **après** écriture et **avant** exécution (éviter la fenêtre TOCTOU).
- Outils courants : Sparkle (macOS, signatures EdDSA obligatoires), WinSparkle, electron-updater (vérification de signature du publisher sous Windows, signature de code sous macOS), Tauri updater (signatures obligatoires), MSIX/App Installer, Squirrel.
- Plan de compromission de la clé de mise à jour : rotation prévue, possibilité de révocation.

## 4. Installation, services et permissions sur le poste

À faire :
- **Installation par machine** dans `C:\Program Files\…` (inscriptible uniquement par les administrateurs) ou `/Applications`, `/opt`, `/usr` ; une installation par utilisateur (`%LOCALAPPDATA%`) ne doit jamais être exécutée avec des privilèges élevés.
- **Aucun fichier ou répertoire inscriptible par tous** dans l'arborescence d'installation, ni dans les chemins utilisés par un service privilégié.
- **Services / démons** : compte de service dédié et minimal (Windows : `NT SERVICE\<nom>` ou LocalService plutôt que LocalSystem ; Linux : utilisateur dédié + durcissement systemd de l'axe 5 §3 ; macOS : `launchd` avec utilisateur dédié) ; chemins d'exécutables **entre guillemets** (Windows, chemins de service non quotés) ; ACL strictes sur la clé de registre du service.
- **Chargement de bibliothèques (DLL hijacking)** : `SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_SYSTEM32 | LOAD_LIBRARY_SEARCH_APPLICATION_DIR)` au démarrage, `LoadLibraryEx` avec chemins absolus, pas de chargement depuis le répertoire courant ; Linux : pas de `RPATH`/`RUNPATH` relatif ou inscriptible ; macOS : Library Validation (Hardened Runtime).
- **Élévation** : demander l'élévation uniquement pour l'étape qui en a besoin (manifest `asInvoker` par défaut, helper privilégié minimal et authentifié — macOS `SMAppService` / privileged helper avec vérification de signature du client XPC).
- **Désinstallation** propre (services, tâches planifiées, clés, certificats racine éventuellement ajoutés — à éviter absolument d'ajouter une AC racine sur le poste).
- Déploiement en entreprise : MSI/MSIX/PKG silencieux signés, compatibles MDM/GPO, configuration par politiques plutôt que par fichiers modifiables par l'utilisateur pour les réglages de sécurité.

## 5. Durcissement du binaire natif

- **Langage sûr en mémoire** pour les nouveaux composants qui traitent des entrées externes (Rust, Go, C#, Swift) ; code `unsafe` minimal, revu et fuzzé (axe 4 §3).
- Options de compilation (rappel axe 4 §3) :
  - GCC/Clang : `-D_FORTIFY_SOURCE=3 -fstack-protector-strong -fstack-clash-protection -fcf-protection=full -fPIE -pie -Wl,-z,relro,-z,now -Wl,-z,noexecstack` ;
  - MSVC : `/GS /guard:cf /DYNAMICBASE /HIGHENTROPYVA /NXCOMPAT /CETCOMPAT /sdl` ; activer CFG et la compatibilité CET (shadow stack) ;
  - Rust : profil release avec `overflow-checks = true` si pertinent, `panic = "abort"` selon le contexte, dépendances auditées (`cargo audit`, `cargo vet`).
- **Fuzzing** des parseurs de formats de fichiers et de protocoles (libFuzzer, AFL++, cargo-fuzz) en continu.
- **Sanitizers** en CI (ASan, UBSan, TSan) sur les tests.
- Pas de symboles de debug ni de chemins de build dans les binaires livrés (symboles conservés en interne pour l'analyse des crashs).

## 6. Confinement à l'exécution (sandbox OS)

Objectif : qu'une vulnérabilité exploitée dans le processus qui lit un fichier ou du contenu réseau ne donne ni accès aux données de l'utilisateur ni persistance.

- **Architecture multi-processus** : un processus « courtier » privilégié minimal + des processus de rendu/parsing sans privilèges, sans réseau, sans accès fichiers, qui communiquent par IPC validée (modèle de Chromium).
- **Windows** : AppContainer / Less Privileged AppContainer, Job Objects (interdiction de créer des processus enfants, limites), jetons restreints et niveau d'intégrité bas pour les processus de parsing, politiques d'atténuation via `SetProcessMitigationPolicy` ou `UpdateProcThreadAttribute` (ACG `ProhibitDynamicCode`, CIG `MicrosoftSignedOnly`/signature, désactivation des appels système Win32k, `ImageLoadPolicy` NoRemoteImages/NoLowMandatoryLabelImages).
- **macOS** : App Sandbox (entitlements minimaux : accès fichiers par sélection utilisateur `com.apple.security.files.user-selected.read-only`, réseau client seulement si nécessaire) ; services XPC pour isoler les parseurs ; Hardened Runtime.
- **Linux** : seccomp-bpf, Landlock, namespaces (via bubblewrap pour les sous-processus), Flatpak/Snap ; bloquer explicitement l'accès aux sockets privilégiés (Docker, D-Bus système) que seccomp/Landlock ne confinent pas par défaut.
- Contrôles d'application en entreprise compatibles (WDAC/AppLocker, Gatekeeper, fapolicyd) : binaires signés et stables facilitent les listes blanches des clients.

## 7. Electron

Electron combine un navigateur et Node.js : une XSS peut devenir une exécution de code sur le poste. Configuration minimale de chaque `BrowserWindow` :

```js
const win = new BrowserWindow({
  webPreferences: {
    contextIsolation: true,      // défaut depuis Electron 12 — ne jamais désactiver
    nodeIntegration: false,      // défaut — ne jamais activer pour du contenu distant
    sandbox: true,               // défaut depuis Electron 20 pour les renderers
    webSecurity: true,
    allowRunningInsecureContent: false,
    preload: path.join(__dirname, "preload.js"),
  },
});
// N'exposer qu'une API minimale et typée depuis le preload
// preload.js : contextBridge.exposeInMainWorld("api", { ouvrir: (id) => ipcRenderer.invoke("doc:ouvrir", String(id)) });

// Valider l'émetteur de chaque message IPC
ipcMain.handle("doc:ouvrir", (event, id) => {
  if (new URL(event.senderFrame.url).origin !== "app://local") throw new Error("origine refusée");
  if (!/^[0-9a-f-]{36}$/.test(id)) throw new Error("id invalide");
  return ouvrirDocument(id);
});
// Contrôler la navigation et les nouvelles fenêtres
app.on("web-contents-created", (_, contents) => {
  contents.on("will-navigate", (e, url) => { if (!url.startsWith("app://local/")) e.preventDefault(); });
  contents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith("https://")) shell.openExternal(url);   // après validation d'une liste blanche si possible
    return { action: "deny" };
  });
});
```

Autres règles :
- Charger l'interface depuis un protocole personnalisé local (`protocol.handle("app", …)`) plutôt que `file://` ; CSP stricte dans les pages (cible web §3).
- Jamais de `shell.openExternal` avec une URL non validée (schémas `file:`, `smb:`, protocoles personnalisés → exécution).
- Ne pas exposer `ipcRenderer` brut, `require`, ou des fonctions génériques (`exec`, `readFile(chemin)`) via `contextBridge`.
- `session.setPermissionRequestHandler` : refuser par défaut caméra, micro, notifications, géolocalisation, sauf besoin.
- **Fuses Electron** au packaging (`@electron/fuses`) : `RunAsNode` désactivé, `EnableNodeOptionsEnvironmentVariable` désactivé, `EnableNodeCliInspectArguments` désactivé, `EnableEmbeddedAsarIntegrityValidation` et `OnlyLoadAppFromAsar` activés, `EnableCookieEncryption` activé.
- Electron et Chromium **à jour** (chaque version majeure n'est supportée que quelques mois ; les failles Chromium s'appliquent).
- Audit : `electronegativity` sur le code source.

## 8. Tauri

- Tauri v2 : système de **capabilities/permissions** — n'autoriser que les commandes et plugins nécessaires, par fenêtre, avec portées (`scope`) restreintes (ex. accès fichiers limité à `$APPDATA/mon-app/**`).
- Commandes Rust (`#[tauri::command]`) : valider chaque argument, ne pas exposer d'opérations génériques (shell, fichiers arbitraires).
- CSP stricte dans `tauri.conf.json` ; patron d'**isolation** (iframe d'isolation qui intercepte les messages IPC) pour les applications qui chargent des dépendances front-end tierces.
- Plugin shell : liste blanche des programmes et arguments.
- Updater : signatures obligatoires, clé privée en coffre de la CI.

## 9. Secrets locaux et stockage

- Stocker jetons et secrets dans le coffre de l'OS : **Windows** DPAPI (`ProtectedData`, portée utilisateur) ou Credential Manager ; **macOS** Keychain ; **Linux** Secret Service (libsecret / KWallet) ; Electron : `safeStorage` ; .NET : Data Protection avec protection de clé DPAPI.
- Aucun secret partagé par l'éditeur dans le binaire (clé d'API privée, mot de passe de base embarqué, clé de licence de signature) : tout client distribué est public.
- Fichiers de données locaux sensibles : permissions restreintes à l'utilisateur (`0600`, ACL), chiffrement avec une clé protégée par le coffre de l'OS si nécessaire (SQLCipher pour SQLite).
- Fichiers temporaires créés de façon sûre (`mkstemp`, `GetTempFileName` + ACL, `tempfile` Python) et supprimés.
- Journaux et dumps : pas de jetons ni de contenu utilisateur sensible ; rapports de crash avec consentement et filtrage.

## 10. IPC, serveurs locaux et gestionnaires d'URL

**IPC locale** :
- Named pipes Windows avec ACL explicite (pas `Everyone`), `PIPE_REJECT_REMOTE_CLIENTS` ; sockets Unix dans un répertoire `0700` ; XPC macOS avec vérification de la signature de l'appelant (`setCodeSigningRequirement` / audit token).
- Authentifier l'appelant, valider chaque message par schéma, limiter les opérations exposées.

**Serveur HTTP local** (souvent utilisé pour communiquer avec une extension ou une page web) :
- Écoute uniquement sur `127.0.0.1`/`::1`, port aléatoire si possible.
- **Protection contre le DNS rebinding** : vérifier que l'en-tête `Host` vaut exactement `127.0.0.1:<port>` ou `localhost:<port>`.
- Vérifier l'en-tête `Origin` en liste blanche exacte ; CORS fermé par défaut.
- Exiger un **jeton aléatoire** (généré au lancement, transmis hors bande) sur chaque requête.
- Aucune action sensible déclenchable par une simple requête GET ou un formulaire inter-sites ; attention aux nouvelles restrictions des navigateurs sur l'accès au réseau local (Private Network Access) qui exigent des en-têtes de prévol spécifiques — les implémenter sans élargir l'accès.

**Gestionnaires d'URL personnalisés** (`monapp://…`) :
- Toute page web peut les déclencher : traiter chaque paramètre comme hostile, liste blanche des actions, aucune action destructrice ou exécution sans confirmation explicite de l'utilisateur ; ne jamais passer un paramètre d'URL à un shell ou comme chemin de fichier sans validation.

## 11. Traitement de fichiers non fiables, plugins et extensions

- Les fichiers ouverts par l'utilisateur (documents, projets, archives, images, polices) sont des entrées hostiles : parseurs en langage sûr ou fuzzés, exécutés dans un processus confiné (§6), limites de taille et de récursion, protection zip-slip et zip-bomb, XML sans entités externes.
- **Pas d'exécution automatique** de macros, scripts ou hooks contenus dans un fichier ou un dossier de projet (ex. fichiers de configuration de projet qui lancent des commandes à l'ouverture) sans consentement explicite et mémorisé par dossier de confiance (« workspace trust »).
- **Plugins / extensions** : modèle de permissions, signature des plugins, catalogue contrôlé, exécution dans un processus séparé avec API restreinte ; afficher clairement à l'utilisateur ce qu'un plugin peut faire.
- Liens et chemins dans les documents : ne pas ouvrir automatiquement des URL `file://` ou des partages réseau (fuite de hash NTLM sous Windows via chemins UNC).

## 12. Authentification, licences et télémétrie

- Connexion utilisateur : OAuth 2.1 + PKCE via le **navigateur système** avec redirection sur boucle locale (`http://127.0.0.1:<port éphémère>/callback`, RFC 8252) ; jamais de formulaire d'identifiants maison dans l'application pour un IdP tiers ; jetons dans le coffre de l'OS (§9).
- **Licences / anti-piratage** : toute vérification locale est contournable ; la valeur protégée doit être côté serveur (fonctionnalités en ligne, signature serveur de licences avec clé publique embarquée, révocation). L'obfuscation et l'anti-débogage n'ajoutent que du coût pour l'attaquant.
- **Télémétrie** : consentement selon la juridiction, minimisation, transport TLS, pas de contenu utilisateur ni d'identifiants stables non nécessaires.

## 13. Synthèse par axe pour le desktop

| Axe | Spécificités desktop essentielles |
|---|---|
| 1 Périmètre | Serveurs de mise à jour et de téléchargement derrière CDN, domaines dédiés, sommes publiées sur un canal distinct |
| 2 Client/app | Signature + horodatage, notarisation macOS, mises à jour signées, Electron/Tauri durcis, gestionnaires d'URL sûrs |
| 3 Identité | OAuth navigateur système + boucle locale + PKCE, IPC authentifiée, helper privilégié vérifiant la signature de l'appelant |
| 4 Code | Langage sûr en mémoire, options de compilation, fuzzing des parseurs, SBOM et provenance des binaires |
| 5 Exécution | Sandbox OS (AppContainer, App Sandbox, seccomp/Landlock), architecture multi-processus, services au moindre privilège |
| 6 Données | Coffre de l'OS pour les secrets, fichiers locaux en `0600`, TLS vérifié pour tous les appels |
| 7 Détection | Rapports de crash (avec consentement), canal de divulgation, procédure de révocation de certificat/clé de mise à jour, notification CRA |

## 14. Vérification et outillage

| Vérification | Outil / méthode |
|---|---|
| Signature Windows | `signtool verify /pa /v /all` sur chaque EXE/DLL/MSI ; horodatage présent |
| Signature macOS | `codesign --verify --deep --strict`, `spctl --assess`, `stapler validate` ; `codesign -d --entitlements - MonApp.app` (entitlements minimaux) |
| Durcissement binaire | `checksec --file` (Linux), `winchecksec app.exe` (Windows) : PIE/ASLR, NX/DEP, CFG, RELRO, canaries |
| DLL hijacking | Process Monitor (filtre `NAME NOT FOUND` sur `.dll`) au lancement : aucune recherche dans des répertoires inscriptibles |
| Permissions d'installation | `icacls "C:\Program Files\MonApp"` ; `find /opt/monapp -perm -o+w` → vide |
| Services | Chemins quotés, compte de service minimal, `systemd-analyze security` |
| Electron | `electronegativity -i src/` ; vérifier les fuses (`npx @electron/fuses read --app MonApp.app`) |
| Mise à jour | Servir une mise à jour non signée / signée par une autre clé / de version inférieure → refusée |
| Serveur local | Requête avec `Host: evil.example` ou sans jeton → refusée ; requête depuis une page tierce → refusée |
| Gestionnaire d'URL | `monapp://` avec paramètres malformés ou chemins `..` → aucune action sans confirmation |

## 15. Checklist desktop par palier

**Palier 1**
- [ ] Tous les binaires signés (HSM) avec horodatage ; notarisation + agrafage macOS
- [ ] Mises à jour vérifiées par signature avec clé publique embarquée ; anti-rollback
- [ ] Installation par machine non inscriptible par les utilisateurs ; services au moindre privilège, chemins quotés
- [ ] Aucun secret d'éditeur embarqué ; secrets utilisateur dans le coffre de l'OS
- [ ] Options de compilation durcies ; dépendances suivies (SCA, SBOM)
- [ ] Electron : contextIsolation, sandbox, pas de nodeIntegration, IPC validée ; Tauri : capabilities minimales

**Palier 2**
- [ ] Confinement OS (AppContainer / App Sandbox / seccomp+Landlock) pour les composants qui traitent des entrées externes
- [ ] Protection DLL hijacking et Library Validation ; helper privilégié vérifiant l'appelant
- [ ] Serveur local / IPC authentifiés (jeton, Host, Origin, ACL)
- [ ] Fuses Electron ; CSP stricte dans les interfaces web embarquées
- [ ] Provenance SLSA et signatures Sigstore pour les binaires publiés
- [ ] Fuzzing des parseurs de fichiers

**Palier 3**
- [ ] Architecture multi-processus avec parseurs sans privilèges
- [ ] Nouveaux composants exposés en langage sûr en mémoire
- [ ] Métadonnées de mise à jour à la TUF (rôles séparés, racine hors ligne, expiration)
- [ ] Politiques d'atténuation Windows avancées (ACG, CIG, Win32k off) sur les processus de rendu
- [ ] Pentest du client et de son mécanisme de mise à jour ; procédure de révocation de clé testée
