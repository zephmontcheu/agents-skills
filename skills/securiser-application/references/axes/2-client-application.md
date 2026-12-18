# Axe 2 — Client et application

> Objectif : durcir l'application telle qu'elle s'exécute et telle que le client (navigateur, appareil mobile, poste de travail) la reçoit, pour que le client ne puisse ni être retourné contre l'utilisateur ni servir à contourner les règles du serveur.
> Actifs concernés : applications web, applications mobiles iOS/Android, logiciels desktop, et la couche applicative des backends.
> Risques couverts : XSS et injection côté navigateur, clickjacking, vol de session, scripts tiers compromis (Magecart), mauvaise configuration (A02), échec ouvert (A10), application reconditionnée ou instrumentée, binaire falsifié.
> Correspondances : OWASP A02, A05 (côté client), A08, A10 · ASVS 5.0 V3 (Web Frontend), V13 (Configuration), V16 (Erreurs) · MASVS-RESILIENCE, MASVS-PLATFORM · PCI DSS 6.4.3 / 11.6.1.

## Sommaire
1. Le principe qui gouverne tout l'axe
2. Configuration sécurisée de l'application (A02)
3. Gestion des erreurs et échec fermé (A10)
4. En-têtes HTTP de sécurité (socle commun)
5. Cookies et stockage côté client
6. Scripts tiers et intégrité (SRI, inventaire, PCI DSS)
7. CORS
8. Intégrité du client distribué : signature, attestation, RASP
9. Vérification
10. Pièges fréquents
11. Checklist par palier

---

## 1. Le principe qui gouverne tout l'axe

**Le client appartient à l'attaquant.** Tout contrôle exécuté sur un terminal que l'utilisateur maîtrise (obfuscation, anti-débogage, détection de root/jailbreak, RASP mobile, validation JavaScript, licence locale) élève le coût d'une attaque mais reste contournable par un adversaire déterminé. Conséquences pratiques pour l'agent :

- Toute décision d'authentification, d'autorisation, de prix, de quota, d'éligibilité ou de logique métier est **réappliquée côté serveur**.
- Les contrôles client servent à : protéger l'utilisateur légitime (CSP, isolation d'origine), produire des **signaux** que le serveur vérifie (attestation d'intégrité signée), et ralentir la rétro-ingénierie.
- Aucun secret partagé dans un client distribué (clé d'API privée, clé de chiffrement « cachée », mot de passe de base). Un secret embarqué est un secret publié.

## 2. Configuration sécurisée de l'application (A02)

La mauvaise configuration est passée au rang 2 de l'OWASP Top 10:2025. Elle vient presque toujours de réglages par défaut ou de différences entre environnements.

À faire :
- **Mode production explicite** : désactiver le mode debug, les consoles interactives (Werkzeug debugger, Spring Boot Actuator non protégé, `/__debug__`, Django `DEBUG=False`, Rails `consider_all_requests_local=false`, ASP.NET `ASPNETCORE_ENVIRONMENT=Production`), les pages de statut détaillées, les listings de répertoires.
- **Supprimer les comptes et secrets par défaut** ; échouer au démarrage si une variable de configuration sensible manque ou a une valeur d'exemple (« changeme », clé de démo).
- **Endpoints techniques** (métriques, santé, profiling, Actuator, `/metrics`, `/debug/pprof`) : sur un port interne non exposé, ou authentifiés. N'exposer publiquement qu'un `/healthz` minimal sans détail.
- **Fichiers sensibles servis par erreur** : bloquer `/.git/`, `/.env`, `*.bak`, `*.sql`, `*.map` (source maps en production si le code révèle de la logique sensible), `composer.json`, `web.config`, sauvegardes.
- **Versions** : retirer les bannières (`Server`, `X-Powered-By`, `X-AspNet-Version`), non pour la sécurité réelle mais pour réduire la reconnaissance automatisée.
- **Configuration comme code** : les réglages de sécurité sont dans le dépôt, revus, et identiques entre préprod et prod (seules les valeurs de secrets changent). Un test automatisé vérifie au démarrage les invariants (debug off, cookies `Secure`, HSTS présent).
- **Méthodes HTTP** : n'autoriser que celles utilisées par route ; désactiver TRACE.
- **Téléversements** : taille maximale, types vérifiés par contenu (magic bytes) et non par extension, stockage hors de la racine web, noms générés côté serveur, servis avec `Content-Disposition: attachment` et `X-Content-Type-Options: nosniff` depuis un domaine séparé si possible.

## 3. Gestion des erreurs et échec fermé (A10)

Nouvelle catégorie OWASP 2025 : les conditions exceptionnelles (timeouts, exceptions, valeurs nulles, courses) produisent souvent un **échec ouvert**.

À faire :
- **Échec fermé** : si le service d'autorisation, de validation de jeton, de vérification de signature ou de quota est indisponible ou lève une exception, la requête est **refusée**. Rechercher dans le code les `try/except` qui renvoient `True`/`pass` autour d'un contrôle de sécurité.

```python
# MAUVAIS : une panne du moteur d'autorisation ouvre l'accès
def peut_lire(user, doc):
    try:
        return authz.check(user, "read", doc)
    except Exception:
        return True

# BON : échec fermé + journalisation
def peut_lire(user, doc) -> bool:
    try:
        return authz.check(user, "read", doc) is True
    except Exception:
        log.warning("authz_indisponible", extra={"user": user.id, "doc": doc.id})
        return False
```

- **Messages génériques** côté client (« Une erreur est survenue, référence ABC123 »), détails (pile, requête SQL, chemins) uniquement dans les journaux serveur avec l'identifiant de corrélation.
- **Gestionnaire global d'exceptions** dans chaque framework, qui garantit qu'aucune trace ne sort.
- **Conditions de course** sur les opérations à enjeu (solde, coupon, stock, vote) : transactions avec verrouillage (`SELECT … FOR UPDATE`), contraintes d'unicité, clés d'idempotence. Tester par requêtes concurrentes.
- **Délais** (timeouts) sur tous les appels sortants, avec comportement défini à l'expiration (refus, valeur sûre).
- **Tests d'injection de fautes** : couper la base, le cache, l'IdP, le KMS en préprod et vérifier que l'application refuse proprement.

## 4. En-têtes HTTP de sécurité (socle commun)

Concerne tout ce qui est servi à un navigateur (application web, SPA, pages d'un backend, WebView). Le détail par type de page (stratégie de nonces, Trusted Types, isolation d'origine) est dans `cibles/web.md`.

Socle à poser sur **toutes** les réponses HTML :

```http
Strict-Transport-Security: max-age=31536000; includeSubDomains
Content-Security-Policy: default-src 'self'; script-src 'nonce-{ALEATOIRE}' 'strict-dynamic'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'; upgrade-insecure-requests
X-Content-Type-Options: nosniff
Referrer-Policy: strict-origin-when-cross-origin
Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=(), usb=()
Cross-Origin-Opener-Policy: same-origin
Cross-Origin-Resource-Policy: same-origin
```

Règles :
- **HSTS par paliers** : 300 s → 1 jour → 1 semaine → 1 mois → 1 an, en vérifiant chaque sous-domaine (un sous-domaine encore en HTTP devient inaccessible). `preload` seulement après plusieurs mois à 1 an sans incident : le retrait de la liste de préchargement prend des semaines.
- **CSP** : déployer d'abord en `Content-Security-Policy-Report-Only` avec `report-to` (en-tête `Reporting-Endpoints`), corriger, puis basculer en blocage. Préférer nonces ou hash + `'strict-dynamic'` aux listes de domaines (contournables via CDN mutualisés).
- `frame-ancestors` remplace `X-Frame-Options` (garder `X-Frame-Options: DENY` seulement pour de vieux navigateurs si nécessaire).
- `Clear-Site-Data: "cache", "cookies", "storage"` sur la réponse de déconnexion.
- **Retirer les en-têtes obsolètes** : `X-XSS-Protection` (mettre `0` si un équipement l'ajoute), `Public-Key-Pins` (HPKP), `Expect-CT`, `Report-To` (remplacé par `Reporting-Endpoints`).
- Réponses d'API JSON : `Content-Type: application/json`, `X-Content-Type-Options: nosniff`, `Cache-Control: no-store` pour les données personnelles, pas besoin de CSP complexe (`default-src 'none'; frame-ancestors 'none'` suffit).
- Poser les en-têtes à **un seul endroit** (middleware applicatif ou proxy), testé automatiquement, pour éviter doublons et contradictions.

Le script `scripts/verifier_entetes_http.py <url>` du skill contrôle ce socle.

## 5. Cookies et stockage côté client

À faire :
- Cookie de session : `Set-Cookie: __Host-session=<valeur>; Path=/; Secure; HttpOnly; SameSite=Lax` (ou `Strict` si aucun lien entrant ne doit conserver la session). Le préfixe `__Host-` impose `Secure`, `Path=/` et l'absence de `Domain` : le cookie ne fuit pas vers les sous-domaines.
- **Jamais de jeton d'accès ou de refresh token dans `localStorage`/`sessionStorage`** : lisibles par tout XSS. Pour une SPA, patron BFF (Backend-for-Frontend) : le serveur garde les jetons OAuth, le navigateur n'a qu'un cookie de session `HttpOnly` (voir axe 3).
- Données sensibles mises en cache : `Cache-Control: no-store` sur les pages authentifiées contenant des données personnelles.
- Mobile et desktop : stockage des secrets uniquement dans le coffre matériel/OS (Keystore, Keychain/Secure Enclave, DPAPI, libsecret) — détails dans `cibles/mobile.md` et `cibles/desktop.md`.

## 6. Scripts tiers et intégrité (SRI, inventaire, PCI DSS)

Les attaques de type Magecart compromettent un script tiers exécuté dans le navigateur de l'acheteur : invisible pour toutes les défenses serveur.

À faire :
- **Inventaire écrit** de chaque script chargé (premier et tiers) avec justification métier, propriétaire, page(s) concernée(s).
- **Autoriser** explicitement chaque script via la CSP (nonces/hash) ; supprimer les gestionnaires de balises qui injectent n'importe quoi en production, ou les restreindre fortement.
- **Intégrité** : Subresource Integrity sur les ressources statiques versionnées :

```html
<script src="https://cdn.exemple.net/lib@4.2.1/lib.min.js"
        integrity="sha384-<empreinte base64>"
        crossorigin="anonymous"></script>
```

  SRI ne convient pas aux scripts tiers que l'éditeur modifie dynamiquement : dans ce cas, auto-héberger une version figée, ou isoler le script dans une iframe sandboxée d'une autre origine, ou surveiller les changements.
- **Pages de paiement (PCI DSS v4.0.1, obligatoire depuis le 31 mars 2025)** :
  - 6.4.3 : chaque script est autorisé, son intégrité est assurée, et un inventaire avec justification est tenu ;
  - 11.6.1 : un mécanisme détecte et alerte sur toute modification non autorisée des scripts **et des en-têtes HTTP de sécurité** tels que reçus par le navigateur du client, au minimum chaque semaine (ou en continu).
  - Ces exigences imposent l'inventaire, la justification, l'intégrité et l'alerte ; le blocage actif est un renforcement recommandé, pas une obligation.
  - Même avec un paiement externalisé en iFrame (SAQ A), le marchand doit confirmer que sa page hôte n'est pas vulnérable aux attaques par script.
- Mettre à jour les dépendances front-end comme les dépendances serveur (axe 4 : SCA, SBOM).

## 7. CORS

CORS **assouplit** la politique de même origine ; mal configuré, il ouvre les données à n'importe quel site.

À faire :
- Par défaut, **aucun** en-tête CORS (même origine uniquement).
- Si nécessaire : liste blanche exacte d'origines comparées en égalité stricte, jamais de réflexion de l'en-tête `Origin` reçu, jamais de comparaison par sous-chaîne ou regex mal ancrée (`exemple.fr.attaquant.com`).
- `Access-Control-Allow-Credentials: true` uniquement avec une origine explicite, jamais avec `*`, et jamais pour l'origine `null`.
- Ajouter `Vary: Origin` quand la réponse dépend de l'origine.
- Limiter `Access-Control-Allow-Methods` et `-Headers` au nécessaire ; `Access-Control-Max-Age` raisonnable (≤ 2 h).
- CORS n'est pas une protection CSRF ni un contrôle d'accès : l'API vérifie toujours l'authentification et l'autorisation.

## 8. Intégrité du client distribué : signature, attestation, RASP

S'applique aux applications mobiles et desktop. Détails d'implémentation dans `cibles/mobile.md` et `cibles/desktop.md`.

**Signature de code et notarisation** (prouver l'éditeur et l'intégrité du binaire) :
- Clés de signature générées et conservées dans un HSM (exigence CA/B Forum pour la signature de code ; validité maximale des certificats de signature de code ramenée à 460 jours depuis le 1er mars 2026).
- Horodatage sécurisé (RFC 3161) systématique pour que la signature reste valide après expiration du certificat.
- macOS : Developer ID + Hardened Runtime + notarisation + agrafage du ticket. Windows : Authenticode via service de signature à clés en HSM cloud. Mobile : clés de signature des stores protégées (Play App Signing, comptes Apple avec MFA).
- **Mises à jour** : le client vérifie la signature ou l'empreinte de la mise à jour avant de remplacer le binaire, sur un canal TLS, avec protection contre le retour à une version vulnérable (voir le framework TUF).

**Attestation d'intégrité vérifiée côté serveur** :
- Android : Play Integrity API ; le serveur génère un nonce aléatoire lié à la requête, le client obtient un verdict signé, le **serveur** le déchiffre/vérifie et applique la politique (par ex. exiger `MEETS_DEVICE_INTEGRITY` pour une opération sensible, `MEETS_STRONG_INTEGRITY` pour les plus critiques).
- iOS : App Attest (DCAppAttestService) pour prouver une instance légitime de l'application sur un appareil Apple ; DeviceCheck pour des bits d'état par appareil. App Attest n'atteste pas l'intégrité du système iOS lui-même (OWASP MASWE-0054).
- Le verdict est un **signal de risque** parmi d'autres : prévoir une dégradation (fonctions limitées, vérification supplémentaire) plutôt qu'un blocage brutal qui pénalise les ROM personnalisées ou les outils d'accessibilité.

**Durcissement et RASP client** (App Shielding) :
- Obfuscation (renommage, aplatissement du flot de contrôle, chiffrement des chaînes), anti-tampering (vérification de signature au runtime), anti-débogage, anti-hooking (Frida, Xposed), détection root/jailbreak/émulateur.
- À réserver aux applications à fort enjeu (banque, paiement, jeux, DRM) ; mesurer l'impact batterie et les faux positifs ; ne jamais en faire la seule barrière.
- Profil MASVS-R pour formaliser ces exigences.

**RASP serveur** (JVM, .NET, Node.js) : instrumentation qui surveille les puits sensibles (SQL, commandes OS, désérialisation, fichiers) avec suivi des données contaminées. Utile en complément, y compris sur le trafic interne et les dépendances ; mesurer le surcoût sur les chemins chauds avant d'activer le blocage.

## 9. Vérification

| Contrôle | Comment vérifier |
|---|---|
| En-têtes | `python scripts/verifier_entetes_http.py https://app.exemple.fr` ; observatoires publics (Mozilla HTTP Observatory) |
| CSP efficace | Aucune `unsafe-inline`/`unsafe-eval` dans `script-src` ; rapports CSP sans violation légitime restante |
| Debug désactivé | Provoquer une erreur 500 en préprod configurée comme la prod : aucune trace dans la réponse |
| Fichiers sensibles | `curl -s -o /dev/null -w '%{http_code}' https://app/.git/HEAD` → 404/403 |
| Cookies | Inspecter `Set-Cookie` : `Secure; HttpOnly; SameSite`, préfixe `__Host-` |
| CORS | `curl -H 'Origin: https://evil.example' -I https://api/…` → pas d'`Access-Control-Allow-Origin` en retour |
| Échec fermé | Couper l'IdP/le moteur d'autorisation en préprod → requêtes protégées refusées |
| Attestation | Requête sensible sans jeton d'attestation ou avec nonce rejoué → refus côté serveur |
| Signature | `codesign --verify --deep --strict --verbose=2 App.app`, `spctl -a -vv App.app`, `signtool verify /pa /v app.exe` |

## 10. Pièges fréquents

- CSP avec `'unsafe-inline'` « temporaire » : elle n'apporte alors presque plus rien contre XSS.
- HSTS `preload` activé le premier jour alors qu'un sous-domaine interne est encore en HTTP.
- Vérifier le verdict d'attestation **dans l'application** au lieu du serveur : un hook le remplace par `true`.
- Biométrie implémentée comme un booléen local (contournable par Frida) au lieu de déverrouiller une clé matérielle.
- Reflet de l'en-tête `Origin` dans `Access-Control-Allow-Origin` avec credentials.
- Messages d'erreur détaillés en production « pour le support ».
- Clé d'API d'un service payant embarquée dans l'application mobile « obfusquée ».

## 11. Checklist par palier

**Palier 1 — socle**
- [ ] Mode production vérifié (debug, consoles, listings, endpoints techniques)
- [ ] Gestionnaire global d'erreurs, messages génériques, échec fermé sur les contrôles de sécurité
- [ ] HSTS (palier progressif), CSP (au minimum report-only + `frame-ancestors`), `nosniff`, `Referrer-Policy`
- [ ] Cookies de session `__Host-`, `Secure`, `HttpOnly`, `SameSite`
- [ ] Aucun secret dans un client distribué
- [ ] CORS fermé par défaut ou en liste blanche exacte
- [ ] Binaires/apps signés, mises à jour vérifiées

**Palier 2 — industrialisation**
- [ ] CSP stricte à nonces/hash en blocage, Trusted Types là où c'est possible
- [ ] Inventaire et intégrité des scripts tiers ; surveillance PCI DSS 6.4.3 / 11.6.1 sur les pages de paiement
- [ ] COOP/CORP, Permissions-Policy, Clear-Site-Data à la déconnexion
- [ ] Attestation Play Integrity / App Attest vérifiée côté serveur sur les opérations sensibles
- [ ] Notarisation macOS, signature HSM Windows avec horodatage
- [ ] Tests d'injection de fautes et de concurrence sur les flux à enjeu

**Palier 3 — haute criticité**
- [ ] Isolation d'origine complète (COEP) si compatible, domaines séparés pour le contenu utilisateur
- [ ] App Shielding / RASP client sous profil MASVS-R, mesuré et supervisé
- [ ] RASP serveur sur les services critiques après mesure de surcoût
- [ ] Surveillance continue (et non hebdomadaire) des scripts et en-têtes reçus par le navigateur

Voir aussi : `cibles/web.md` (CSP détaillée, Trusted Types, Fetch Metadata), `cibles/mobile.md`, `cibles/desktop.md`, axe 3 (BFF, sessions), axe 4 (encodage et validation dans le code).
