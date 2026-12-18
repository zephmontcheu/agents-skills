# Cible — Application web

> Périmètre : applications rendues côté serveur (Django, Rails, Laravel, Spring MVC, ASP.NET, Express + templates), applications monopages (React, Vue, Angular, Svelte), frameworks hybrides (Next.js, Nuxt, SvelteKit, Remix), sites e-commerce et pages de paiement, back-offices.
> Référentiels : OWASP Top 10:2025, ASVS 5.0 (V1, V2, V3 Web Frontend, V5, V7, V13), OWASP Cheat Sheet Series, PCI DSS 6.4.3 / 11.6.1 pour les pages de paiement.
> Lire avec : axe 2 (socle d'en-têtes, configuration, erreurs), axe 3 (sessions, BFF), axe 4 (encodage, injections). Ce fichier détaille ce qui est **propre au web**.

## Sommaire
1. Repérer le type d'application web
2. Injections côté serveur (A05)
3. XSS : encodage, assainissement, CSP stricte, Trusted Types
4. CSRF et requêtes inter-sites : SameSite, Fetch Metadata, jetons
5. Sessions et authentification dans le navigateur
6. En-têtes de sécurité : configuration complète et déploiement progressif
7. Isolation inter-origines (COOP, COEP, CORP)
8. Scripts tiers, Magecart et pages de paiement
9. Redirections, téléversements, SSRF et autres puits web
10. Spécificités des frameworks
11. SPA et frameworks hybrides
12. Contenu généré par les utilisateurs
13. Synthèse par axe pour une application web
14. Vérification et outillage
15. Checklist web par palier

---

## 1. Repérer le type d'application web

Avant d'agir, identifier dans le code :
- **Rendu** : serveur (templates), client (SPA qui appelle une API), hybride (SSR + hydratation, server actions).
- **Authentification** : cookie de session serveur, jetons OAuth dans le navigateur (à migrer vers BFF), IdP externe.
- **Où sont posés les en-têtes** : middleware applicatif, reverse proxy (nginx, Caddy, Traefik), CDN, plateforme (Vercel, Netlify, Cloudflare Pages, `vercel.json`/`_headers`/`netlify.toml`).
- **Scripts tiers** : analytics, chat, A/B testing, tag manager, widgets de paiement.
- **Pages de paiement** : intégration directe, iFrame du prestataire, redirection.

Le script `scripts/detecter_contexte.py` aide à ce repérage.

## 2. Injections côté serveur (A05)

À faire :
- Requêtes paramétrées / ORM partout ; pour les fragments dynamiques (colonne de tri, direction), **liste blanche**.

```python
COLONNES_TRI = {"date": "created_at", "montant": "amount"}
col = COLONNES_TRI.get(request.args.get("tri"), "created_at")
sens = "DESC" if request.args.get("sens") == "desc" else "ASC"
rows = db.execute(text(f"SELECT id, amount FROM commandes WHERE client_id = :cid ORDER BY {col} {sens}"),
                  {"cid": ctx.client_id})
```

- Méfiance envers les échappatoires des ORM : `raw()`, `extra()`, `whereRaw`, `$queryRawUnsafe`, `Sequelize.literal`, `FromSqlRaw` avec interpolation.
- Pas d'évaluation dynamique (`eval`, `new Function`, `vm.runInNewContext` n'est pas un bac à sable).
- **Injection de templates serveur** : ne jamais compiler un template construit à partir d'une entrée (Jinja2 `Template(user_input)`, `render_template_string`, Handlebars `compile(user)`).
- **Désérialisation** : jamais de `pickle`, `unserialize()` PHP, `Marshal.load`, `ObjectInputStream` sur des cookies ou paramètres ; JSON + schéma.
- **Injection d'en-têtes / de journaux** : refuser `\r\n` dans les valeurs reflétées dans des en-têtes (`Location`, `Set-Cookie`) et neutraliser dans les journaux.
- **Pollution de prototype** (JavaScript) : ne pas fusionner récursivement des objets non fiables (`_.merge`, `Object.assign` profond maison) ; filtrer `__proto__`, `constructor`, `prototype` ; `Object.create(null)` pour les dictionnaires ; validation par schéma.

## 3. XSS : encodage, assainissement, CSP stricte, Trusted Types

Trois couches, toutes nécessaires.

**1. Encodage contextuel (prévention principale)** : moteur de templates à échappement automatique activé, et respect des contextes :

| Contexte | Bonne pratique | Piège |
|---|---|---|
| Corps HTML | Échappement automatique du moteur | `|safe`, `{!! !!}`, `v-html`, `dangerouslySetInnerHTML`, `th:utext`, `Html.Raw` |
| Attribut | Valeur entre guillemets + échappement d'attribut | Attributs non quotés, `href`/`src` avec `javascript:` (valider le schéma : `https:` seulement) |
| JavaScript | Passer les données via `data-*` ou un bloc `<script type="application/json">` puis `JSON.parse` | Interpoler une variable dans un `<script>` |
| URL | `encodeURIComponent` par composant | Concaténer des paramètres |
| CSS | Éviter les valeurs dynamiques ; liste blanche | `style` construit à partir d'une entrée |

**2. Assainissement** quand du HTML riche fourni par l'utilisateur doit être affiché : DOMPurify (navigateur), `nh3`/`bleach` (Python), `sanitize-html`, OWASP Java HTML Sanitizer — configuration en liste blanche de balises/attributs ; assainir **au rendu** (ou à l'écriture et au rendu), mettre à jour la bibliothèque.

**3. CSP stricte (limitation de l'impact)** :

Variante à nonces (pages rendues par un serveur) :
```http
Content-Security-Policy: script-src 'nonce-R4nd0mB4se64' 'strict-dynamic' https: 'unsafe-inline'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'; require-trusted-types-for 'script'; report-to csp
Reporting-Endpoints: csp="https://exemple.fr/csp-rapports"
```
- `https:` et `'unsafe-inline'` dans `script-src` sont **ignorés** par les navigateurs qui comprennent `'strict-dynamic'`/nonces ; ils ne servent que de repli pour les très vieux navigateurs.
- Nonce : ≥ 128 bits aléatoires, **régénéré à chaque réponse**, jamais mis en cache (attention aux CDN qui cachent le HTML : nonce figé = CSP inutile ; dans ce cas utiliser les hash).
- Chaque `<script>` légitime porte `nonce="…"` ; les scripts qu'il charge héritent de la confiance via `'strict-dynamic'`.
- Supprimer les gestionnaires inline (`onclick="…"`) et les URL `javascript:` : les remplacer par `addEventListener`.

Variante à hash (SPA et pages statiques, HTML mis en cache) :
```http
Content-Security-Policy: script-src 'sha256-<hash du script d'amorçage>' 'strict-dynamic'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'
```

Middleware Express (exemple de nonce) :
```js
import crypto from "node:crypto";
app.use((req, res, next) => {
  res.locals.nonce = crypto.randomBytes(16).toString("base64");
  res.setHeader("Content-Security-Policy",
    `script-src 'nonce-${res.locals.nonce}' 'strict-dynamic'; object-src 'none'; base-uri 'none'; ` +
    `form-action 'self'; frame-ancestors 'none'; report-to csp`);
  res.setHeader("Reporting-Endpoints", 'csp="/csp-rapports"');
  next();
});
// Dans le template : <script nonce="<%= nonce %>" src="/app.js"></script>
```

Déploiement : `Content-Security-Policy-Report-Only` d'abord, collecte des rapports (endpoint qui accepte `application/reports+json`, avec limitation de débit), corrections, puis blocage ; garder le report-only d'une politique plus stricte en parallèle pour préparer l'étape suivante.

**4. Trusted Types (DOM-XSS)** : `require-trusted-types-for 'script'` force les puits dangereux (`innerHTML`, `outerHTML`, `document.write`, `eval`, `script.src`, `setTimeout(string)`) à recevoir des objets typés produits par une politique. Démarrer en report-only, créer une politique unique qui assainit (DOMPurify a l'option `RETURN_TRUSTED_TYPE`), ajouter `trusted-types <noms-de-politiques>`. Angular et plusieurs frameworks le supportent nativement.

## 4. CSRF et requêtes inter-sites : SameSite, Fetch Metadata, jetons

Défense en couches :
1. **Cookies `SameSite=Lax`** (défaut des navigateurs modernes, mais l'expliciter) ou `Strict` ; ne jamais `SameSite=None` sans nécessité (et alors `Secure` + défenses ci-dessous obligatoires).
2. **Pas d'effet de bord sur GET/HEAD** (Lax laisse passer les navigations GET de premier niveau).
3. **Fetch Metadata** (Resource Isolation Policy) côté serveur : refuser les requêtes inter-sites qui ne sont pas des navigations simples.

```python
SURS = {"same-origin", "same-site", "none"}   # "none" = saisie d'URL / favori
def politique_isolation(req) -> bool:
    site = req.headers.get("Sec-Fetch-Site")
    if site is None:                 # navigateur ancien ou client non-navigateur : laisser passer (autres défenses)
        return True
    if site in SURS:
        return True
    # inter-sites : n'autoriser que les navigations GET de premier niveau
    return (req.method == "GET"
            and req.headers.get("Sec-Fetch-Mode") == "navigate"
            and req.headers.get("Sec-Fetch-Dest") not in ("object", "embed"))
# Exempter explicitement les endpoints conçus pour l'inter-sites (webhooks, CORS public) — liste blanche.
```
4. **Jeton anti-CSRF** (synchronizer token ou double-submit signé lié à la session) pour les formulaires et les requêtes d'état quand l'application doit supporter de vieux navigateurs ou des cookies `SameSite=None` — utiliser celui du framework (Django, Rails, Laravel, Spring Security, ASP.NET Antiforgery).
5. Pour les API JSON appelées par la SPA : exiger `Content-Type: application/json` (déclenche un preflight CORS en inter-origines) et un en-tête personnalisé ; ne pas accepter `text/plain` ou `application/x-www-form-urlencoded` sur ces routes.

**Clickjacking** : `frame-ancestors 'none'` (ou `'self'`, ou la liste des origines qui ont le droit d'intégrer).

## 5. Sessions et authentification dans le navigateur

- Cookie `__Host-` + `Secure` + `HttpOnly` + `SameSite` (axe 2 §5) ; régénération à la connexion ; révocation serveur (axe 3 §5).
- **Jamais** de jetons d'accès/refresh dans `localStorage`, `sessionStorage`, IndexedDB ou un cookie lisible en JavaScript.
- Déconnexion : invalider côté serveur + `Clear-Site-Data: "cache", "cookies", "storage"` + déconnexion IdP (RP-initiated logout) si SSO.
- `autocomplete="current-password"` / `"new-password"` / `"one-time-code"` et `autocomplete="webauthn"` sur le champ identifiant pour l'interface conditionnelle des passkeys.
- Formulaires de connexion servis uniquement en HTTPS, sur une page sans scripts tiers.
- Messages d'erreur identiques pour identifiant inconnu / mot de passe faux ; même temps de réponse.

## 6. En-têtes de sécurité : configuration complète et déploiement progressif

Ensemble cible pour une application web authentifiée :

```http
Strict-Transport-Security: max-age=31536000; includeSubDomains
Content-Security-Policy: <politique stricte §3>
X-Content-Type-Options: nosniff
Referrer-Policy: strict-origin-when-cross-origin
Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=(self), usb=()
Cross-Origin-Opener-Policy: same-origin
Cross-Origin-Resource-Policy: same-origin
Cache-Control: no-store                  # pages authentifiées avec données personnelles
```

Exemple nginx (en-têtes répétés dans chaque bloc `location` qui définit ses propres `add_header`, car nginx n'hérite pas les `add_header` dans ce cas) :

```nginx
# La CSP à nonce est posée par l'application (le nonce doit changer à chaque réponse) ; nginx pose le reste.
server {
    listen 443 ssl;
    http2 on;
    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header Referrer-Policy "strict-origin-when-cross-origin" always;
    add_header Permissions-Policy "camera=(), microphone=(), geolocation=()" always;
    add_header Cross-Origin-Opener-Policy "same-origin" always;
    add_header Cross-Origin-Resource-Policy "same-origin" always;
    proxy_hide_header X-Powered-By;
    server_tokens off;
}
```

Plateformes : Next.js (`headers()` dans `next.config.js` pour les en-têtes statiques, middleware pour la CSP à nonce), Netlify/Cloudflare Pages (`_headers`), Vercel (`vercel.json`), Django (`SecurityMiddleware`, `django-csp`), Rails (`content_security_policy` initializer), Spring Security (`headers()` DSL), ASP.NET (middleware `NetEscapades.AspNetCore.SecurityHeaders`), Express (`helmet` avec configuration explicite).

**HSTS par paliers** : `max-age=300` → `86400` → `604800` → `2592000` → `31536000`, vérifier tous les sous-domaines à chaque palier ; `preload` seulement après une période stable, en sachant que le retrait prend des semaines.

## 7. Isolation inter-origines (COOP, COEP, CORP)

- **COOP `same-origin`** : la page ne partage pas son groupe de contexte de navigation avec les fenêtres ouvertes inter-origines (protège contre XS-Leaks, `window.opener`). Utiliser `same-origin-allow-popups` si la page ouvre des pop-ups OAuth/paiement qui doivent lui répondre.
- **CORP** sur les ressources : `same-origin` (ou `same-site`) pour empêcher leur chargement par d'autres sites ; `cross-origin` pour les ressources publiques volontairement partagées.
- **COEP `require-corp`** (ou `credentialless`) : nécessaire pour l'isolation complète (`crossOriginIsolated`, accès à `SharedArrayBuffer`). Casse les intégrations tierces non compatibles : inventorier avant, déployer en `Cross-Origin-Embedder-Policy-Report-Only`.
- Domaine séparé (pas un sous-domaine du domaine principal, idéalement un domaine enregistrable distinct) pour le **contenu utilisateur** (fichiers téléversés, pages publiées par les utilisateurs).

## 8. Scripts tiers, Magecart et pages de paiement

- Inventaire écrit et justifié de chaque script, propriétaire, page concernée (exigé par PCI DSS 6.4.3 sur les pages de paiement).
- Autorisation via CSP (nonces/hash) ; SRI pour les ressources versionnées ; auto-hébergement des bibliothèques figées.
- **Aucun script tiers non indispensable sur les pages de connexion et de paiement** (analytics, chat, A/B testing en sont exclus).
- Gestionnaire de balises : restreint aux balises validées, publication soumise à revue, comptes protégés par passkeys.
- Surveillance des scripts et en-têtes **tels que reçus par le navigateur** (PCI DSS 11.6.1, au moins hebdomadaire, idéalement continue) : rapports CSP, solution de surveillance côté client, ou contrôle synthétique qui charge la page et compare hash des scripts et en-têtes à une référence.
- Paiement : préférer l'iFrame ou la redirection hébergée par le prestataire (champs de carte jamais dans votre DOM) ; même en SAQ A, confirmer que la page hôte n'est pas vulnérable aux attaques par script.

## 9. Redirections, téléversements, SSRF et autres puits web

- **Redirections ouvertes** : paramètres `next`, `returnUrl`, `redirect_uri` → liste blanche de chemins relatifs (commençant par `/` mais pas `//` ni `/\`) ou d'origines exactes.
- **Téléversements** : taille maximale, détection du type par contenu, renommage côté serveur, stockage hors racine web (stockage objet privé), service depuis un domaine séparé avec `Content-Disposition: attachment`, `X-Content-Type-Options: nosniff`, CSP `sandbox` ; analyse antivirus si les fichiers sont redistribués ; images ré-encodées (supprime métadonnées EXIF et charges polyglottes) ; SVG traités comme du HTML (assainis ou servis en `attachment`) ; archives : protection zip-slip et zip-bomb.
- **SSRF** (aperçus de liens, import par URL, webhooks sortants) : axe 1 §7 (proxy sortant, vérification de l'IP après résolution, pas de redirections non revalidées, blocage IMDS).
- **Traversée de chemin** : résoudre le chemin canonique et vérifier le préfixe.
- **XXE** : parseurs XML durcis (axe 4).
- **Web cache deception / poisoning** : ne mettre en cache que les réponses explicitement publiques ; clé de cache incluant les en-têtes qui influencent la réponse ; ne pas refléter d'en-têtes non clés (`X-Forwarded-Host`) dans la réponse.
- **Énumération** : messages et délais identiques sur inscription, connexion, mot de passe oublié.
- **Request smuggling** : composants HTTP à jour et cohérents (CDN, proxy, serveur), HTTP/2 de bout en bout quand possible, rejet des requêtes avec `Content-Length` et `Transfer-Encoding` contradictoires.

## 10. Spécificités des frameworks

| Framework | Points à contrôler |
|---|---|
| React | `dangerouslySetInnerHTML` (exiger DOMPurify), URL `javascript:` dans `href` (React avertit mais n'empêche pas toujours), `ref.current.innerHTML` |
| Angular | `bypassSecurityTrust*` interdit sauf revue ; Trusted Types supportés nativement ; ne pas désactiver le sanitizer |
| Vue | `v-html`, templates compilés à l'exécution depuis une entrée (`template:` dynamique) |
| Next.js | Server Actions = endpoints publics (authentifier et autoriser dans chacune) ; middleware ne suffit pas comme seul contrôle d'accès ; ne pas exposer de secrets via `NEXT_PUBLIC_*` ; CSP à nonce via middleware ; maintenir Next à jour (failles de contournement de middleware passées) |
| Nuxt / SvelteKit / Remix | Même logique : chaque `server route`/`action`/`loader` vérifie l'autorisation ; variables d'environnement publiques vs privées |
| Django | `DEBUG=False`, `ALLOWED_HOSTS`, `SECURE_*` settings, `CSRF_COOKIE_SECURE`, `SESSION_COOKIE_SECURE`, `mark_safe` audité, `django-csp` |
| Rails | `protect_from_forgery`, `html_safe`/`raw` audités, `config.force_ssl`, strong parameters (mass assignment) |
| Laravel | `{!! !!}` audité, `$fillable`/`$guarded`, `APP_DEBUG=false`, middleware CSRF, `Gate`/`Policy` pour l'autorisation |
| Spring | Spring Security (CSRF, headers), Thymeleaf `th:text` vs `th:utext`, `@PreAuthorize` sur les méthodes, Actuator restreint |
| ASP.NET Core | Antiforgery, `Html.Raw` audité, `[Authorize]` + politiques, Data Protection keys persistées et protégées |
| Express | `helmet` configuré explicitement, `express-rate-limit`, `cookie` options, pas de `res.send(req.query…)` brut, `trust proxy` correctement réglé |
| PHP | `htmlspecialchars($v, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8')`, PDO avec requêtes préparées et `PDO::ATTR_EMULATE_PREPARES=false`, `session.cookie_*` |

## 11. SPA et frameworks hybrides

- **BFF** pour l'authentification (axe 3 §6) ; sinon au minimum jetons en mémoire, durées très courtes, refresh token lié (DPoP) ou rotation.
- L'API derrière la SPA applique toutes les autorisations (la SPA n'est qu'une interface) — voir `cibles/api.md`.
- CSP par hash du script d'amorçage ou nonce via le serveur qui sert l'`index.html`.
- Source maps : ne pas les publier en production si elles exposent de la logique ou des commentaires sensibles (ou les servir derrière authentification).
- Variables d'environnement « publiques » du bundler (`VITE_*`, `NEXT_PUBLIC_*`, `REACT_APP_*`) : considérées comme publiées.
- Routage client : la protection d'une route côté client n'est qu'ergonomique.
- Service workers : portée minimale, mise à jour contrôlée, ne pas mettre en cache des réponses authentifiées sensibles.
- `postMessage` : toujours vérifier `event.origin` en liste blanche et valider `event.data` ; cibler une origine précise à l'envoi (jamais `"*"` pour des données sensibles).

## 12. Contenu généré par les utilisateurs

- Markdown : rendu puis assainissement (les rendus Markdown autorisent souvent le HTML brut) ; liens externes avec `rel="noopener noreferrer ugc"`.
- Images externes : proxy d'images (évite le pistage et le contenu mixte) ; attention, un proxy d'images est un vecteur SSRF (axe 1 §7).
- Mentions, liens, aperçus : protections anti-SSRF et anti-phishing.
- Modération et limitation de débit contre le spam et l'abus.

## 13. Synthèse par axe pour une application web

| Axe | Spécificités web essentielles |
|---|---|
| 1 Périmètre | CDN + WAF (OWASP CRS), origine verrouillée, limitation sur login/inscription/recherche, anti-bot sur les flux sensibles |
| 2 Client/app | CSP stricte, HSTS par paliers, COOP/CORP, cookies `__Host-`, scripts tiers inventoriés, mode production |
| 3 Identité | BFF, passkeys (interface conditionnelle), sessions révocables, CSRF, autorisation par objet côté serveur |
| 4 Code | Encodage contextuel, ORM sans échappatoires, pas de SSTI/désérialisation, SCA front + back, DAST ZAP authentifié |
| 5 Exécution | Conteneurs Restricted, serveur applicatif sans privilèges, egress fermé |
| 6 Données | TLS 1.3 + hybride PQC, `no-store` sur les pages personnelles, rien de sensible dans les URL |
| 7 Détection | Journalisation authN/authZ, rapports CSP exploités, surveillance PCI 11.6.1, security.txt |

## 14. Vérification et outillage

| Vérification | Outil / méthode |
|---|---|
| En-têtes | `python scripts/verifier_entetes_http.py https://app` ; Mozilla HTTP Observatory ; CSP Evaluator (Google) |
| Scan dynamique | OWASP ZAP baseline (`zap-baseline.py -t https://preprod`) puis full scan authentifié en préprod |
| XSS | Tests unitaires de rendu avec charges de test (`<img src=x onerror=…>`) dans chaque champ affiché ; aucune exécution |
| CSRF | Formulaire de test hébergé sur une autre origine → requête refusée |
| Cookies | Outils de développement : attributs `Secure`, `HttpOnly`, `SameSite`, préfixe |
| Scripts tiers | Liste des scripts chargés par page (DevTools / Lighthouse) comparée à l'inventaire |
| Redirections | `?next=//evil.example` et `?next=https://evil.example` → refusés |
| Dépendances front | `npm audit --omit=dev`, OSV-Scanner, Renovate |

## 15. Checklist web par palier

**Palier 1**
- [ ] Échappement automatique actif, échappatoires recensées et justifiées
- [ ] Requêtes paramétrées partout, aucune désérialisation non fiable
- [ ] Cookies `__Host-`/`Secure`/`HttpOnly`/`SameSite`, sessions régénérées et révocables
- [ ] HSTS en cours de montée, `nosniff`, `Referrer-Policy`, `frame-ancestors`, CSP au moins en report-only
- [ ] Protection CSRF (SameSite + jeton du framework ou Fetch Metadata)
- [ ] Redirections en liste blanche ; téléversements contrôlés
- [ ] Pas de jetons dans le stockage du navigateur

**Palier 2**
- [ ] CSP stricte à nonces/hash en blocage, rapports exploités
- [ ] Trusted Types au moins en report-only
- [ ] Politique Fetch Metadata en blocage
- [ ] COOP `same-origin`, CORP, Permissions-Policy, Clear-Site-Data
- [ ] BFF pour les SPA
- [ ] Inventaire des scripts tiers ; pages de paiement conformes PCI DSS 6.4.3 / 11.6.1
- [ ] DAST authentifié en préprod à chaque release

**Palier 3**
- [ ] Trusted Types en blocage
- [ ] COEP / isolation complète là où c'est compatible ; domaine séparé pour le contenu utilisateur
- [ ] Surveillance continue côté client des scripts et en-têtes, blocage des modifications non autorisées
- [ ] Revue de sécurité manuelle des flux métier sensibles à chaque évolution
