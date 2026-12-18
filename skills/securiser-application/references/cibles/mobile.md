# Cible — Application mobile (iOS, Android, multiplateforme)

> Périmètre : applications natives Android (Kotlin/Java) et iOS (Swift/Objective-C), multiplateformes (React Native, Flutter, Kotlin Multiplatform, .NET MAUI, Capacitor/Ionic), SDK mobiles, et le backend qu'elles appellent.
> Référentiels : OWASP MAS — MASVS v2 (8 catégories, 24 contrôles : STORAGE, CRYPTO, AUTH, NETWORK, PLATFORM, CODE, RESILIENCE, PRIVACY), MASWE (faiblesses), MASTG (tests). Profils combinables : **L1** (socle), **L2** (avancé), **R** (résilience), **P** (vie privée) — une application bancaire vise typiquement L2 + R + P.
> Lire avec : axe 2 §8 (attestation, RASP), axe 3 (OAuth mobile, biométrie), axe 6 (crypto). Rappel : l'appareil est contrôlé par l'utilisateur, potentiellement l'attaquant — **le backend décide**.

## Sommaire
1. Modèle de menaces mobile
2. MASVS-STORAGE : stockage des données et des secrets
3. MASVS-CRYPTO : clés matérielles
4. MASVS-AUTH : authentification, biométrie liée à une clé, OAuth
5. MASVS-NETWORK : transport, ATS, Network Security Config, épinglage
6. MASVS-PLATFORM : IPC, liens profonds, WebView, écran
7. MASVS-CODE : dépendances, mises à jour, validation
8. MASVS-RESILIENCE : attestation, durcissement, RASP
9. MASVS-PRIVACY : permissions, traceurs, déclarations
10. Multiplateforme : React Native, Flutter, Capacitor, MAUI
11. Backend des applications mobiles
12. Synthèse par axe pour le mobile
13. Vérification et outillage
14. Checklist mobile par palier (et profils MASVS)

---

## 1. Modèle de menaces mobile

Adversaires à considérer :
- **Autre application malveillante** sur le même appareil (IPC, intents, schémas d'URL, presse-papiers, services d'accessibilité, superpositions d'écran).
- **Réseau hostile** (Wi-Fi public, proxy d'interception).
- **Personne ayant l'appareil en main** (vol, appareil déverrouillé, sauvegardes).
- **Utilisateur malveillant de sa propre application** (rétro-ingénierie, instrumentation Frida, application reconditionnée, émulateurs, fermes d'appareils) pour contourner des règles métier, voler des API, frauder.
- **Chaîne logicielle** (SDK publicitaires/analytics, mises à jour OTA).

Conséquence : tout secret, toute règle et toute décision critique vivent côté serveur ; le client fournit des signaux vérifiables.

## 2. MASVS-STORAGE : stockage des données et des secrets

À faire :
- **Aucun secret codé en dur** (clé d'API privée, secret OAuth client, clé de chiffrement, identifiants). Un client mobile est un client **public** au sens OAuth : il n'a pas de secret.
- Jetons et données sensibles :
  - **Android** : clé dans l'**Android Keystore** (matériel : TEE ou StrongBox), données chiffrées avec cette clé (via Google Tink ou `Cipher` AES-GCM). La bibliothèque Jetpack Security Crypto (`EncryptedSharedPreferences`) est dépréciée : migrer vers Tink + Keystore (ou DataStore + Tink). Jamais de jeton en clair dans `SharedPreferences`, SQLite, fichiers externes.
  - **iOS** : **Keychain** avec la classe de protection adaptée — `kSecAttrAccessibleWhenUnlockedThisDeviceOnly` (ou `WhenPasscodeSetThisDeviceOnly` pour les plus sensibles) ; jamais `NSUserDefaults`, plist, fichiers non protégés. Fichiers avec `NSFileProtectionComplete`.
- **Sauvegardes** :
  - Android : `android:allowBackup="false"` ou règles `dataExtractionRules` (Android 12+) / `fullBackupContent` excluant bases, préférences et fichiers sensibles.
  - iOS : attribut `ThisDeviceOnly` sur le Keychain (non migré), `isExcludedFromBackup` sur les fichiers sensibles.
- **Fuites involontaires** :
  - Journaux : aucun jeton ni donnée personnelle dans Logcat / `os_log` en release (supprimer les logs via R8/ProGuard `-assumenosideeffects` ou un logger désactivé en release).
  - Presse-papiers : interdire la copie des champs sensibles ; Android 13+ : marquer le contenu sensible (`ClipDescription.EXTRA_IS_SENSITIVE`).
  - Claviers : `inputType="textPassword"`/`textNoSuggestions`, `secureTextEntry`, désactiver l'autocorrection sur les champs sensibles.
  - Caches HTTP, WebView et captures d'écran du sélecteur d'applications (§6).
  - Stockage externe partagé : jamais pour des données sensibles.
- **Effacement** : à la déconnexion, supprimer jetons, caches et bases locales ; prévoir l'effacement à distance côté serveur (révocation).

## 3. MASVS-CRYPTO : clés matérielles

Android — clé AES liée au matériel, utilisable seulement après authentification biométrique forte :

```kotlin
val spec = KeyGenParameterSpec.Builder("cle_jetons",
        KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
    .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
    .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
    .setKeySize(256)
    .setUserAuthenticationRequired(true)
    .setUserAuthenticationParameters(0, KeyProperties.AUTH_BIOMETRIC_STRONG)   // 0 = à chaque usage
    .setInvalidatedByBiometricEnrollment(true)       // nouvelle empreinte ajoutée => clé invalidée
    .setIsStrongBoxBacked(true)                       // si disponible ; prévoir un repli TEE
    .build()
KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore").apply { init(spec) }.generateKey()
```

iOS — élément Keychain protégé par la biométrie actuelle (invalidé si l'ensemble biométrique change) :

```swift
var erreur: Unmanaged<CFError>?
let acces = SecAccessControlCreateWithFlags(nil,
    kSecAttrAccessibleWhenPasscodeSetThisDeviceOnly,
    .biometryCurrentSet, &erreur)!
let requete: [String: Any] = [
    kSecClass as String: kSecClassGenericPassword,
    kSecAttrAccount as String: "refresh_token",
    kSecAttrAccessControl as String: acces,
    kSecValueData as String: jeton,
]
SecItemDelete(requete as CFDictionary)
SecItemAdd(requete as CFDictionary, nil)
```

Clés asymétriques dans le Secure Enclave (`kSecAttrTokenIDSecureEnclave`, P-256) pour signer des preuves (DPoP, liaison d'appareil).

Règles : algorithmes de l'axe 6 ; aléa via `SecureRandom` / `SecRandomCopyBytes` ; pas de clé dérivée d'un identifiant d'appareil ; attestation de clé (Android Key Attestation) côté serveur pour les usages critiques.

## 4. MASVS-AUTH : authentification, biométrie liée à une clé, OAuth

- **OAuth 2.1 + PKCE via le navigateur système** : `ASWebAuthenticationSession` (iOS), Custom Tabs (Android), bibliothèque AppAuth. Jamais de WebView embarquée pour saisir des identifiants (l'application pourrait les lire, et les passkeys/SSO du navigateur ne fonctionnent pas).
- Redirection par **App Links / Universal Links vérifiés** (fichiers `assetlinks.json` / `apple-app-site-association` sur le domaine) plutôt que des schémas personnalisés capturables par une autre application.
- **Passkeys** natives (Credential Manager Android, `ASAuthorizationPlatformPublicKeyCredentialProvider` iOS) liées au domaine.
- **Biométrie** : ne **jamais** se contenter du booléen « succès » (contournable en une ligne avec Frida). La biométrie doit **déverrouiller une clé matérielle** (`BiometricPrompt` avec `CryptoObject` + `BIOMETRIC_STRONG` sous Android ; élément Keychain avec `.biometryCurrentSet` sous iOS) qui sert ensuite à déchiffrer le refresh token ou à signer un défi serveur.
- Jetons : accès courts, refresh token avec rotation ou lié par DPoP (clé dans Keystore/Secure Enclave).
- Opérations sensibles : step-up côté serveur (réauthentification ou signature d'un défi par une clé protégée par biométrie).
- Session côté serveur révocable ; déconnexion à distance.

## 5. MASVS-NETWORK : transport, ATS, Network Security Config, épinglage

- **iOS — App Transport Security** : aucune exception `NSAllowsArbitraryLoads` ; exceptions par domaine seulement si inévitables et documentées.
- **Android — Network Security Config** :

```xml
<!-- res/xml/network_security_config.xml, référencé par android:networkSecurityConfig -->
<network-security-config>
    <base-config cleartextTrafficPermitted="false">
        <trust-anchors><certificates src="system" /></trust-anchors>
    </base-config>
    <domain-config>
        <domain includeSubdomains="true">api.exemple.fr</domain>
        <pin-set expiration="2027-06-30">
            <pin digest="SHA-256">base64-cle-publique-actuelle=</pin>
            <pin digest="SHA-256">base64-cle-publique-de-secours=</pin>
        </pin-set>
    </domain-config>
    <debug-overrides><trust-anchors><certificates src="user" /></trust-anchors></debug-overrides>
</network-security-config>
```

- **Épinglage de certificat (pinning)** : protège contre les proxys d'interception et les AC compromises, **mais** fragilise la disponibilité lors des rotations (de plus en plus fréquentes avec les certificats à 100 puis 47 jours). Si on épingle :
  - épingler la **clé publique** (SPKI) d'une AC intermédiaire ou de sa propre clé, jamais le certificat feuille ;
  - toujours au moins une **clé de secours** ;
  - **date d'expiration** de l'épinglage et mécanisme de désactivation à distance (configuration signée) ;
  - surveiller les échecs d'épinglage côté serveur.
  Certificate Transparency ne remplace pas l'épinglage (il détecte une émission frauduleuse, il ne la bloque pas). Pour beaucoup d'applications, ATS/NSC stricts + jetons liés + attestation suffisent ; réserver l'épinglage aux applications à fort enjeu (profil L2/R).
- Pas de désactivation de la vérification TLS dans les builds de release (rechercher `TrustManager` permissif, `HostnameVerifier` qui renvoie `true`, `onReceivedSslError` → `proceed()`).

## 6. MASVS-PLATFORM : IPC, liens profonds, WebView, écran

**Composants exportés (Android)** :
- `android:exported="false"` par défaut ; pour chaque composant exporté, permission de niveau `signature` ou validation stricte de l'appelant et des extras.
- `PendingIntent` avec `FLAG_IMMUTABLE` et intent explicite.
- `ContentProvider` : `exported="false"` ou permissions ; requêtes paramétrées (injection SQL locale) ; `grantUriPermissions` restreint ; attention à la traversée de chemin dans `openFile`.
- Ne pas faire confiance aux données reçues par intent (redirection d'intent, « intent spoofing »).

**Liens profonds** (Android App Links, iOS Universal Links, schémas personnalisés) :
- Traiter chaque paramètre comme une entrée non fiable (validation par liste blanche) ; un lien ne doit jamais déclencher seul une action sensible (paiement, changement de paramètres) sans confirmation et authentification.
- Pas de jetons dans les liens profonds.

**WebView** :
- JavaScript désactivé sauf besoin ; `setAllowFileAccess(false)`, `setAllowContentAccess(false)`, `setAllowFileAccessFromFileURLs(false)`, `setAllowUniversalAccessFromFileURLs(false)`.
- Ne charger que des origines en liste blanche (`shouldOverrideUrlLoading`) ; HTTPS uniquement.
- Ponts JavaScript (`addJavascriptInterface`, `WKScriptMessageHandler`) : surface minimale, uniquement pour du contenu de confiance, validation de l'origine de chaque message ; utiliser `WebViewAssetLoader` pour le contenu local.
- iOS : `WKWebView` uniquement (pas `UIWebView`).

**Écran et interface** :
- Android : `WindowManager.LayoutParams.FLAG_SECURE` sur les écrans sensibles (bloque captures, enregistrement, aperçu dans les applications récentes) ; `setFilterTouchesWhenObscured(true)` sur les boutons critiques (tapjacking) ; Android 14+ : détection de capture d'écran.
- iOS : masquer le contenu dans `sceneWillResignActive` (aperçu du sélecteur d'applications), réagir à `UIScreen.capturedDidChangeNotification`.
- Services d'accessibilité : marquer les vues sensibles (`accessibilityDataSensitive` Android 14+) pour les cacher aux services d'accessibilité non système ; ne pas bloquer l'accessibilité légitime.
- Presse-papiers et notifications : pas de données sensibles en clair dans les notifications (écran verrouillé).

## 7. MASVS-CODE : dépendances, mises à jour, validation

- SCA sur Gradle / CocoaPods / SPM / npm (React Native) / pub (Flutter) ; SBOM par version ; revue des SDK tiers (publicité, analytics) : permissions, données collectées, comportement réseau.
- **Version minimale de l'OS** raisonnable (correctifs de sécurité de la plateforme) ; `targetSdkVersion` à jour (obligations du Play Store).
- **Mise à jour forcée** côté serveur : le backend refuse les versions vulnérables (en-tête de version + attestation).
- Mises à jour OTA (CodePush, Expo Updates, Shorebird) : **signature** des bundles vérifiée par l'application (Expo : code signing), canal HTTPS, pas de chargement de code arbitraire hors de ces mécanismes.
- Validation de toutes les entrées : intents, liens, QR codes, fichiers, NFC, réponses réseau.
- Compilation release : debug désactivé (`android:debuggable="false"`), R8/ProGuard activé, symboles retirés, aucune URL de préprod.

## 8. MASVS-RESILIENCE : attestation, durcissement, RASP

**Attestation vérifiée par le serveur** (la mesure la plus rentable) :

Flux Play Integrity (Android) :
1. Le client demande une opération sensible ; le serveur génère un **nonce** aléatoire lié à la requête (ou un `requestHash` pour les requêtes standard).
2. L'application appelle Play Integrity et obtient un jeton chiffré/signé.
3. Le **serveur** déchiffre/vérifie le jeton (API Google ou clés locales), contrôle : nom du paquet, certificat de signature de l'application (`appRecognitionVerdict = PLAY_RECOGNIZED`), nonce/hash, fraîcheur, verdict d'appareil (`MEETS_DEVICE_INTEGRITY`, voire `MEETS_STRONG_INTEGRITY` adossé au démarrage vérifié matériel), licence.
4. Le serveur applique une politique graduée (autoriser, limiter, exiger une vérification supplémentaire, refuser).

Flux App Attest (iOS) :
1. Génération d'une clé App Attest (`DCAppAttestService.generateKey`) et attestation par Apple avec un défi serveur ; le serveur vérifie la chaîne de certificats Apple, l'identifiant de l'application (Team ID + bundle) et enregistre la clé publique.
2. Ensuite, chaque requête sensible est accompagnée d'une **assertion** signée par cette clé sur un défi serveur ; le serveur vérifie la signature et le compteur.
3. App Attest prouve une instance légitime de l'application sur un appareil Apple authentique, **pas** l'intégrité du système iOS (pas d'équivalent de détection de jailbreak garanti — MASWE-0054). DeviceCheck permet de stocker 2 bits d'état par appareil (ex. abus déjà constaté).

**Durcissement client** (profil MASVS-R, applications à fort enjeu) : obfuscation (R8 + outil commercial si nécessaire, chiffrement des chaînes), vérification de signature/intégrité au runtime, détection de débogueur, de hooks (Frida, Xposed, Substrate), de root/jailbreak et d'émulateur, RASP mobile. Contraintes : contournable par un adversaire déterminé, faux positifs (ROM personnalisées, outils d'accessibilité), impact batterie — réagir par dégradation et signal serveur, pas uniquement par fermeture de l'application.

## 9. MASVS-PRIVACY : permissions, traceurs, déclarations

- Permissions minimales, demandées au moment du besoin, avec explication ; permissions approximatives quand c'est suffisant (localisation approximative, sélecteur de photos plutôt qu'accès à toute la galerie).
- Inventaire des SDK tiers et de ce qu'ils collectent ; consentement (RGPD/ePrivacy) avant tout traceur non essentiel.
- iOS : **manifeste de confidentialité** (`PrivacyInfo.xcprivacy`) avec les API à « raison requise » et les domaines de suivi ; App Tracking Transparency si suivi inter-apps.
- Android : section « Sécurité des données » du Play Store exacte ; identifiants publicitaires uniquement avec consentement.
- Minimisation des données collectées ; suppression du compte possible depuis l'application (exigence des stores).
- Profil MASVS-P pour formaliser.

## 10. Multiplateforme : React Native, Flutter, Capacitor, MAUI

| Framework | Points spécifiques |
|---|---|
| React Native | Le bundle JavaScript (même Hermes bytecode) est lisible : aucun secret ni logique sensible ; stockage via `react-native-keychain` ou `expo-secure-store` (Keychain/Keystore), jamais `AsyncStorage` pour des jetons ; WebView (`react-native-webview`) avec `originWhitelist` stricte ; OTA signées ; désactiver le menu de debug en release |
| Flutter | `flutter_secure_storage` (Keychain/Keystore) ; `--obfuscate --split-debug-info` en release ; épinglage via `SecurityContext`/paquets dédiés avec précautions ; canaux de plateforme (`MethodChannel`) = frontière à valider |
| Capacitor / Ionic / Cordova | Application web dans une WebView : appliquer **toute** la cible web (CSP, XSS) + restrictions de navigation, plugins natifs en liste blanche, `allowNavigation` minimal |
| .NET MAUI / Xamarin | `SecureStorage` (Keychain/Keystore), assemblies .NET décompilables : rien de sensible côté client |
| Kotlin Multiplatform | Implémentations `expect/actual` vers Keystore/Keychain ; ne pas mettre de secret dans le code commun |

## 11. Backend des applications mobiles

Le backend mobile est une API publique : appliquer `cibles/api.md` en entier, plus :
- Ne jamais supposer que seule l'application officielle l'appelle (l'API est découvrable par interception) ; attestation (§8) comme signal, autorisation complète dans tous les cas.
- Versionnement : support des anciennes versions limité dans le temps, refus des versions vulnérables.
- Notifications push : pas de données sensibles dans la charge utile ; la notification déclenche une récupération authentifiée.
- Limitation de débit par appareil attesté et par compte (fermes d'appareils, création de comptes en masse).

## 12. Synthèse par axe pour le mobile

| Axe | Spécificités mobiles essentielles |
|---|---|
| 1 Périmètre | Backend derrière WAAP, anti-bot avec signaux d'attestation, limites par appareil |
| 2 Client/app | Attestation Play Integrity / App Attest vérifiée côté serveur, FLAG_SECURE, WebView durcies, RASP si profil R |
| 3 Identité | AppAuth + navigateur système + PKCE, passkeys natives, biométrie liée à une clé, refresh token protégé |
| 4 Code | Aucun secret embarqué, SCA multi-écosystèmes, release sans debug, OTA signées, SDK tiers revus |
| 5 Exécution | Sandbox de l'OS respectée : composants non exportés, permissions `signature`, pas de stockage externe |
| 6 Données | Keystore/Keychain, sauvegardes exclues, ATS/NSC stricts, épinglage raisonné |
| 7 Détection | Télémétrie des échecs d'attestation et d'épinglage, mise à jour forcée, révocation à distance |

## 13. Vérification et outillage

| Vérification | Outil / méthode |
|---|---|
| Analyse statique de l'APK/IPA | MobSF ; `apktool d app.apk` puis recherche de secrets (gitleaks sur le dossier décompilé), `jadx` |
| Manifest Android | Composants `exported="true"`, `allowBackup`, `debuggable`, `usesCleartextTraffic`, `networkSecurityConfig` |
| Info.plist iOS | `NSAppTransportSecurity`, schémas d'URL déclarés, `PrivacyInfo.xcprivacy` |
| Stockage | Sur un appareil de test rooté/jailbreaké **de l'équipe** : inspecter `shared_prefs`, bases SQLite, Keychain → aucun jeton en clair |
| Réseau | Proxy d'interception (Burp/mitmproxy) avec AC utilisateur installée : les builds release doivent refuser la connexion |
| Biométrie | Avec objection/Frida sur sa propre application en test : le contournement du booléen ne doit donner accès à aucun secret |
| Attestation | Requête sensible sans jeton, avec jeton rejoué, avec nonce d'une autre requête → refus serveur |
| Tests MASTG | Dérouler les tests MASTG correspondant au profil visé (L1/L2/R/P) |

## 14. Checklist mobile par palier (et profils MASVS)

**Palier 1 — MASVS-L1**
- [ ] Aucun secret dans le binaire ; client OAuth public avec PKCE via navigateur système
- [ ] Jetons dans Keystore/Keychain uniquement ; sauvegardes excluant les données sensibles
- [ ] ATS / Network Security Config sans trafic en clair ; vérification TLS jamais désactivée
- [ ] Composants non exportés par défaut ; liens profonds validés ; WebView restreintes
- [ ] Pas de journaux sensibles en release ; debug désactivé ; R8/obfuscation de base
- [ ] Backend conforme à `cibles/api.md` (BOLA, débit, validation)

**Palier 2 — MASVS-L2 (+P)**
- [ ] Biométrie liée à une clé matérielle (CryptoObject / `.biometryCurrentSet`)
- [ ] Play Integrity / App Attest vérifiés côté serveur sur les opérations sensibles
- [ ] FLAG_SECURE / masquage des écrans sensibles ; protection anti-tapjacking
- [ ] Refresh tokens en rotation ou liés (DPoP avec clé matérielle)
- [ ] Revue des SDK tiers, manifeste de confidentialité, permissions minimales (profil P)
- [ ] Mise à jour forcée côté serveur des versions vulnérables ; OTA signées

**Palier 3 — MASVS-L2 + R + P**
- [ ] Épinglage SPKI avec clé de secours, expiration et désactivation à distance
- [ ] App Shielding : obfuscation avancée, anti-tampering, anti-hooking, détection root/jailbreak/émulateur, RASP — supervisés côté serveur
- [ ] StrongBox / Secure Enclave et attestation de clé pour les clés critiques
- [ ] Tests MASTG complets (dont résilience) et pentest mobile annuel
