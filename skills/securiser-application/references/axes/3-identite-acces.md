# Axe 3 — Identité et accès

> Objectif : savoir avec certitude **qui** agit (humain, machine, workload, agent IA), lui délivrer des jetons de courte durée et liés, et vérifier sur **chaque** requête qu'il a le droit d'agir sur **cette** ressource précise.
> Actifs concernés : tous (utilisateurs, administrateurs, services, pipelines CI/CD, agents IA).
> Risques couverts : phishing et vol d'identifiants, credential stuffing, détournement de session et de jetons, contournement MFA, BOLA/IDOR, élévation de privilèges, clés d'API partagées, comptes orphelins.
> Correspondances : OWASP A01 (contrôle d'accès, n° 1), A07 (authentification) · API1, API2, API5 · ASVS 5.0 V6 (Authentification), V7 (Sessions), V8 (Autorisation), V9 (Jetons autonomes), V10 (OAuth/OIDC) · NIST SP 800-63-4 · CIS Controls 5, 6.

## Sommaire
1. Architecture : authentification, fédération, autorisation
2. Authentification humaine résistante au phishing (passkeys, MFA)
3. Mots de passe (quand il en reste)
4. Récupération de compte
5. Sessions
6. OAuth 2.1, OIDC et patron BFF
7. Validation des jetons (JWT) et jetons liés (DPoP, mTLS)
8. Autorisation : centralisée, refus par défaut, par objet
9. Choisir RBAC, ABAC ou ReBAC
10. Identités machines, workloads, CI/CD et agents IA
11. Comptes privilégiés et cycle de vie des accès
12. Vérification
13. Pièges fréquents
14. Checklist par palier

---

## 1. Architecture : authentification, fédération, autorisation

Trois fonctions distinctes, à ne pas mélanger dans le code :
- **Authentification** : prouver qui agit.
- **Fédération / délégation** : transmettre cette identité et délivrer des jetons aux applications (OIDC, SAML, OAuth).
- **Autorisation** : décider si cette identité peut faire cette action sur cette ressource, à cet instant.

Règle structurante : **ne pas développer sa propre pile de connexion** sauf si l'authentification est le produit vendu. S'appuyer sur un fournisseur d'identité éprouvé (Keycloak, Authentik, Ory, Zitadel, Auth0/Okta, Entra ID, Cognito, Firebase Auth, Supabase Auth…) et sur des bibliothèques certifiées OIDC côté client.

## 2. Authentification humaine résistante au phishing (passkeys, MFA)

Mots de passe, OTP par SMS et notifications push restent vulnérables au phishing (y compris les proxys de phishing en temps réel qui relaient l'OTP) et à l'ingénierie sociale. Les **passkeys (FIDO2/WebAuthn)** remplacent le secret partagé par une paire de clés : la clé privée ne quitte jamais l'authentificateur, le serveur ne stocke que la clé publique, et la signature est liée à l'origine du site, ce qui neutralise le phishing.

À faire :
- Proposer les passkeys à tous les utilisateurs ; les **imposer** pour administrateurs, développeurs, support et toute personne ayant accès à la production ou aux données de masse.
- Paramètres WebAuthn côté serveur (via une bibliothèque : SimpleWebAuthn, py_webauthn, webauthn4j, go-webauthn…) :
  - `rpId` = domaine enregistrable exact ; vérifier `origin` et `rpIdHash` ;
  - `challenge` aléatoire ≥ 16 octets, à usage unique, expirant (≤ 5 min), stocké côté serveur ;
  - `userVerification: "required"` pour les comptes sensibles ;
  - vérifier et stocker le **compteur de signature** quand il est non nul (détection de clonage).
- Distinguer **passkeys synchronisées** (trousseau cloud : pratiques, mais leur sécurité dépend du compte de synchronisation) et **passkeys liées à l'appareil** (clés matérielles, recommandées pour les comptes privilégiés). Les drapeaux WebAuthn `BE` (Backup Eligibility) et `BS` (Backup State) permettent de les distinguer côté serveur et d'exiger une clé non synchronisée pour l'administration.
- MFA de repli, par ordre de préférence : passkey/clé de sécurité > TOTP (application) > push avec **number matching** > SMS (à éviter, seulement en dernier recours pour le grand public).
- Désactiver les flux qui contournent la MFA : authentification « legacy » (IMAP/POP basic auth), ROPC, Device Code Flow si non utilisé (exploité en 2025–2026 pour contourner la MFA de Microsoft 365).

## 3. Mots de passe (quand il en reste)

À faire (aligné NIST SP 800-63B, révision 4) :
- Longueur minimale : 15 caractères quand le mot de passe est le seul facteur, 8 s'il est combiné à un second facteur ; accepter au moins 64 caractères, tous les caractères Unicode et les espaces.
- Pas de règles de composition arbitraires ni d'expiration périodique ; changement forcé seulement en cas de compromission.
- Refuser les mots de passe connus compromis (liste locale ou API Have I Been Pwned en k-anonymity : seuls les 5 premiers caractères du SHA-1 sont envoyés).
- **Stockage** : Argon2id (paramètres OWASP minimaux : m = 19 Mio, t = 2, p = 1 — à augmenter selon le matériel), ou scrypt, ou bcrypt (coût ≥ 10, attention à la troncature à 72 octets). Jamais de hash rapide (SHA-256, MD5) même salé. Un « pepper » optionnel conservé dans un KMS/HSM, hors base.
- Comparaisons en temps constant ; message identique pour « utilisateur inconnu » et « mot de passe faux » ; temps de réponse homogène.
- Protection contre le credential stuffing : limitation par compte ciblé et par IP (axe 1), détection d'appareils/IP inhabituels, notification à l'utilisateur.

```python
from argon2 import PasswordHasher
ph = PasswordHasher(time_cost=2, memory_cost=19 * 1024, parallelism=1)
h = ph.hash(mot_de_passe)                 # à stocker
ph.verify(h, saisie)                      # lève une exception si invalide
if ph.check_needs_rehash(h): h = ph.hash(saisie)   # migration transparente des paramètres
```

## 4. Récupération de compte

La passkey ne règle pas la récupération : c'est le maillon où échouent beaucoup de déploiements, et la cible favorite de l'ingénierie sociale (appel au support).

À faire :
- Offrir plusieurs facteurs enregistrés (deux passkeys, ou passkey + codes de secours à usage unique, stockés hachés).
- Liens de réinitialisation : jeton aléatoire ≥ 128 bits, stocké haché, usage unique, expiration ≤ 30 min, invalidé au changement d'e-mail ; ne jamais confirmer si l'e-mail existe.
- Après récupération : invalider **toutes** les sessions et refresh tokens, notifier sur tous les canaux connus, période de vigilance (limiter les opérations sensibles 24–72 h).
- Procédure support : vérification d'identité forte et documentée, jamais sur la seule base d'informations publiques ; double validation pour les comptes privilégiés.

## 5. Sessions

Changer de mot de passe n'invalide pas une session active : les incidents récents (fuites de jetons de session, extensions de navigateur détournées, pivot par jetons OAuth volés) montrent que la session est la cible après l'authentification.

À faire :
- Identifiant de session aléatoire ≥ 128 bits, **régénéré** à la connexion et à chaque élévation de privilège.
- Expiration d'inactivité (15–30 min pour les applications sensibles, plus longue pour le grand public avec réauthentification pour les actions sensibles) et durée absolue maximale.
- **Révocation côté serveur** : déconnexion, changement de mot de passe, récupération, suppression de facteur, détection de compromission → invalider la session et tous les refresh tokens associés. Une session uniquement portée par un JWT non révocable ne le permet pas : conserver un état serveur ou une liste de révocation.
- Réauthentification (step-up) pour les actions sensibles : changement d'e-mail, ajout de facteur, virement, export massif, actions d'administration.
- Liste des sessions actives visible par l'utilisateur, avec révocation.
- Lier la session à des signaux (empreinte d'appareil grossière, ASN) pour détecter un vol, sans bloquer brutalement les changements légitimes de réseau.

## 6. OAuth 2.1, OIDC et patron BFF

OAuth 2.1 (Internet-Draft IETF qui consolide la RFC 9700 « OAuth 2.0 Security BCP ») définit un profil sûr par défaut :

- **PKCE obligatoire avec `S256`** pour tous les flux Authorization Code, clients publics **et** confidentiels ; la méthode `plain` est interdite.
- **Flux supprimés** : Implicit et Resource Owner Password Credentials (ROPC).
- **`redirect_uri` en correspondance exacte** (pas de jokers, pas de préfixes).
- **Pas de jeton bearer dans l'URL** (query string).
- **Refresh tokens des clients publics** : liés à l'émetteur (DPoP RFC 9449 ou mTLS RFC 8705) **ou** rotation à chaque usage avec détection de réutilisation qui révoque toute la famille.
- Paramètre `state` (ou PKCE seul selon le profil) contre le CSRF de redirection ; `nonce` OIDC contre le rejeu d'ID Token.
- Indicateurs de ressource (RFC 8707) pour restreindre l'audience du jeton à l'API visée.

**OIDC** : l'ID Token sert à connaître l'utilisateur côté client, **jamais** à appeler une API. Chaque API valide un **jeton d'accès** dont l'audience la désigne.

**Applications navigateur (SPA)** : patron **BFF (Backend-for-Frontend)**. Le BFF est un client confidentiel qui réalise l'échange de code, conserve les jetons côté serveur et ne délivre au navigateur qu'un cookie de session `__Host-`, `HttpOnly`, `Secure`, `SameSite`. Les appels API passent par le BFF qui ajoute le jeton. Résultat : un XSS ne peut plus exfiltrer les jetons (il peut encore agir dans la session, d'où la CSP de l'axe 2).

**Applications mobiles et desktop** : navigateur système (ASWebAuthenticationSession, Custom Tabs, navigateur par défaut) avec PKCE, jamais de WebView embarquée pour saisir les identifiants ; redirection par App Links/Universal Links vérifiés ou boucle locale `127.0.0.1` sur port éphémère (desktop).

**Machine à machine** : Client Credentials avec authentification forte du client (`private_key_jwt` ou mTLS plutôt qu'un secret partagé), scopes minimaux, jetons courts.

## 7. Validation des jetons (JWT) et jetons liés (DPoP, mTLS)

Chaque API qui reçoit un JWT vérifie, via une bibliothèque maintenue :
1. **Algorithme en liste blanche** fixée côté serveur (ex. `RS256`, `ES256`, `EdDSA`) ; rejeter `none` et toute confusion symétrique/asymétrique (ne jamais laisser l'en-tête `alg` choisir).
2. **Signature** avec la clé récupérée depuis le JWKS de l'émetteur attendu (cache avec rafraîchissement, `kid` connu ; ne jamais suivre une URL `jku`/`x5u` fournie dans le jeton).
3. `iss` = émetteur attendu ; `aud` contient cette API ; `exp`, `nbf`, `iat` avec une tolérance d'horloge ≤ 60 s.
4. Scopes / rôles nécessaires à l'opération.
5. Type de jeton (`typ: at+jwt` pour les jetons d'accès RFC 9068) pour éviter qu'un ID Token soit accepté comme jeton d'accès.

```python
import jwt  # PyJWT
from jwt import PyJWKClient
jwks = PyJWKClient("https://idp.exemple.fr/.well-known/jwks.json", cache_keys=True)

def valider(token: str) -> dict:
    cle = jwks.get_signing_key_from_jwt(token).key
    return jwt.decode(
        token, cle,
        algorithms=["RS256", "ES256"],          # liste blanche, jamais lue depuis le jeton
        audience="https://api.exemple.fr",
        issuer="https://idp.exemple.fr/",
        options={"require": ["exp", "iat", "iss", "aud", "sub"]},
        leeway=30,
    )
```

Durées de vie : jeton d'accès 5–15 min ; refresh token avec rotation et durée absolue (ex. 30 jours glissants, 90 jours max) ; ne jamais mettre de données sensibles dans un JWT (il est seulement encodé en base64, pas chiffré).

**Jetons liés à l'émetteur** (sender-constrained) : un jeton volé est inutilisable sans la clé privée du client.
- **DPoP** (RFC 9449) : le client signe une preuve par requête (`htm`, `htu`, `iat`, `jti`, hash du jeton) ; le serveur vérifie la preuve, l'empreinte `cnf.jkt` du jeton et l'unicité du `jti`.
- **mTLS** (RFC 8705) : le jeton est lié à l'empreinte du certificat client (`cnf.x5t#S256`). Adapté au B2B et aux workloads.

## 8. Autorisation : centralisée, refus par défaut, par objet

Le contrôle d'accès défaillant est le risque n° 1 de l'OWASP depuis 2021. Il inclut BOLA (accès à l'objet d'un autre en changeant un identifiant) et BFLA (accès à une fonction d'administration).

Règles :
- **Refus par défaut** : une route sans règle explicite est refusée. Un test automatisé liste toutes les routes et échoue si l'une n'a pas de politique.
- **Point de décision unique** (fonction, middleware ou moteur de politiques) appelé par chaque handler ; pas de conditions éparpillées.
- **Contrôle par objet sur chaque accès** : la passerelle valide le jeton, mais seule la couche métier connaît le propriétaire de l'objet. Charger l'objet **en le filtrant par le périmètre de l'utilisateur** plutôt que le charger puis comparer :

```python
# MAUVAIS : BOLA — n'importe quel utilisateur authentifié lit n'importe quelle facture
facture = db.get(Facture, facture_id)

# BON : la requête elle-même est bornée au locataire et au droit
facture = (db.query(Facture)
             .filter(Facture.id == facture_id,
                     Facture.tenant_id == ctx.tenant_id)
             .one_or_none())
if facture is None or not authz.permet(ctx.user, "lire", facture):
    raise NotFound()          # 404 plutôt que 403 pour ne pas confirmer l'existence
```

- **Multi-locataire** : le `tenant_id` vient du jeton/de la session, jamais d'un paramètre client. Envisager la sécurité au niveau des lignes de la base (PostgreSQL Row-Level Security) comme filet de sécurité.
- **Identifiants non devinables** (UUIDv4/v7) : réduit l'énumération mais **ne remplace pas** le contrôle.
- **Propriétés** (BOPLA) : liste blanche des champs modifiables par rôle (DTO d'entrée), filtrage des champs renvoyés (DTO de sortie) ; jamais de liaison automatique de tout le corps de requête sur le modèle (mass assignment : `is_admin`, `role`, `tenant_id`, `price`).
- **Fonctions d'administration** : routes séparées, contrôle de rôle explicite, idéalement service ou domaine distinct, accès réseau restreint (axe 1).
- **Contrôles côté serveur uniquement** : masquer un bouton dans l'interface n'est pas un contrôle.

## 9. Choisir RBAC, ABAC ou ReBAC

| Modèle | Décision fondée sur | Outils | Idéal pour | Limites |
|---|---|---|---|---|
| RBAC | Rôles globaux ou par tenant | Natif framework, Casbin | Applications internes, rôles uniformes | Explosion des rôles dès qu'il y a du partage par objet |
| ABAC | Attributs sujet / ressource / contexte (heure, pays, montant) | OPA (Rego), AWS Cedar, Cerbos | Règles métier contextuelles, conformité | Lent pour les graphes de partage transitifs |
| ReBAC (Zanzibar) | Graphe de relations `objet#relation@sujet` | OpenFGA, SpiceDB, Ory Keto | Collaboration, multi-locataire complexe, délégation fine aux agents IA | Synchroniser les tuples, opérer un stockage critique, gérer la cohérence (problème du « new enemy », jetons de cohérence type ZedTokens) |

Démarche : commencer par **RBAC cloisonné par tenant + conditions ABAC** dans un module unique. Passer à un moteur externe (PBAC : décisions sorties du code applicatif) quand les règles se dispersent ou qu'il faut auditer les décisions ; passer au ReBAC quand les partages hérités (dossier → document, équipe → projet) deviennent centraux. Exemple de modèle OpenFGA :

```
model
  schema 1.1
type user
type organisation
  relations
    define membre: [user]
    define admin: [user]
type document
  relations
    define organisation: [organisation]
    define proprietaire: [user]
    define lecteur: [user] or proprietaire or membre from organisation
    define editeur: [user] or proprietaire or admin from organisation
```

## 10. Identités machines, workloads, CI/CD et agents IA

Les identités non humaines dépassent largement les identités humaines en entreprise, et beaucoup d'agents IA s'authentifient encore par clés d'API partagées.

À faire :
- **Pas de secret longue durée quand une fédération existe** :
  - CI/CD → cloud : OIDC du fournisseur CI (GitHub Actions, GitLab) vers le cloud (AWS IAM OIDC, GCP Workload Identity Federation, Azure federated credentials), rôle limité au dépôt **et** à la branche/environnement (`sub` contraint).
  - Pods → cloud : IRSA / EKS Pod Identity, GKE Workload Identity, Azure Workload Identity.
  - Service à service : identités **SPIFFE/SPIRE** (certificats X.509 de courte durée) avec mTLS, ou jetons d'audience restreinte.
- **Une identité par workload et par agent**, révocable, avec audience restreinte ; jamais une clé partagée entre services.
- **Agents IA** : chaque agent a sa propre identité ; il agit **au nom** d'un utilisateur via délégation OAuth (jetons à audience et scopes restreints, éventuellement échange de jeton RFC 8693) et ne peut jamais dépasser les droits de l'utilisateur délégant. La spécification MCP s'appuie sur OAuth 2.1 pour l'autorisation des serveurs distants. Détails dans `cibles/ia.md`.
- Clés d'API restantes : préfixe identifiable (pour la détection de secrets), stockage haché côté serveur, scopes, expiration, rotation, rattachement à un propriétaire.

## 11. Comptes privilégiés et cycle de vie des accès

À faire :
- Comptes d'administration **séparés** des comptes du quotidien ; passkeys liées à l'appareil ; pas de messagerie ni de navigation avec un compte admin.
- **Accès juste-à-temps** (élévation temporaire avec approbation et justification) pour la production ; pas de droits permanents « au cas où ».
- **Revue des accès** périodique (trimestrielle pour les privilèges, semestrielle sinon) ; désactivation automatique au départ (SCIM depuis l'annuaire RH/IdP).
- Comptes « bris de glace » : 2 comptes, secrets sous scellé, alertes à chaque usage, testés deux fois par an.
- Moindre privilège sur l'IAM cloud : pas de `*:*`, analyse des permissions inutilisées (CIEM, IAM Access Analyzer), politiques de garde-fou organisationnelles (SCP, Organization Policies).

## 12. Vérification

| Contrôle | Comment vérifier |
|---|---|
| BOLA | Deux comptes A et B : avec le jeton de A, demander chaque ressource de B (lecture, modification, suppression) → 404/403 sur toutes |
| BFLA | Avec un compte non admin, appeler chaque route d'administration → 403 |
| Mass assignment | Ajouter `"role":"admin"`, `"tenant_id":"autre"` dans un PATCH → champ ignoré ou requête rejetée |
| Refus par défaut | Test listant les routes du framework et vérifiant qu'une politique est associée à chacune |
| JWT | Jeton avec `alg: none`, signature altérée, `aud` d'une autre API, expiré → tous rejetés |
| Révocation | Se déconnecter / changer le mot de passe, rejouer l'ancien cookie ou refresh token → rejeté |
| Session | L'identifiant de session change après connexion |
| OAuth | `redirect_uri` modifiée d'un caractère → refusée ; requête sans `code_verifier` → refusée |
| Passkeys admin | Tentative d'accès admin avec mot de passe seul → refusée |
| CI/CD | Aucun secret cloud longue durée dans les variables CI ; rôle assumé limité à la branche protégée |

## 13. Pièges fréquents

- Vérifier le jeton à la passerelle et considérer que tout est autorisé derrière.
- Accepter l'ID Token comme jeton d'accès API.
- Laisser la bibliothèque JWT lire l'algorithme depuis l'en-tête du jeton.
- JWT de 24 h sans révocation possible ; refresh tokens éternels sans rotation.
- Jetons OAuth dans `localStorage` d'une SPA.
- `tenant_id` pris dans le corps de la requête.
- Renvoyer 403 sur une ressource d'un autre tenant (confirme son existence) au lieu de 404.
- Récupération de compte par questions secrètes ou par simple appel au support.
- MFA activée mais protocoles legacy ou Device Code Flow laissés ouverts.
- Rôle CI assumable depuis n'importe quelle branche ou pull request de fork.

## 14. Checklist par palier

**Palier 1 — socle**
- [ ] IdP éprouvé, OAuth 2.1 + PKCE S256 + OIDC, pas d'Implicit ni de ROPC
- [ ] Passkeys/FIDO2 imposées aux administrateurs et développeurs
- [ ] Mots de passe Argon2id, liste de mots de passe compromis, limitation par compte
- [ ] Sessions régénérées, révocables côté serveur, cookies `__Host-`
- [ ] Contrôle d'autorisation par objet dans la couche service, refus par défaut, `tenant_id` issu du jeton
- [ ] Validation JWT complète (alg, signature, iss, aud, exp)
- [ ] Aucun secret cloud longue durée en CI (fédération OIDC)

**Palier 2 — industrialisation**
- [ ] Patron BFF pour les SPA ; navigateur système + PKCE pour mobile/desktop
- [ ] Rotation des refresh tokens avec détection de réutilisation
- [ ] Moteur de politiques (OPA/Cedar/Cerbos) ou module d'autorisation unique audité
- [ ] Step-up sur les actions sensibles, liste des sessions côté utilisateur
- [ ] Workload identity pour tous les pods ; mTLS interne
- [ ] Accès juste-à-temps à la production, revues d'accès, SCIM

**Palier 3 — haute criticité**
- [ ] Jetons liés DPoP ou mTLS pour les clients publics et les API sensibles
- [ ] ReBAC (OpenFGA/SpiceDB) pour le multi-locataire et la délégation aux agents IA
- [ ] Identités SPIFFE/SPIRE pour tous les workloads, identité dédiée par agent IA
- [ ] Passkeys liées à l'appareil (BE=0) exigées pour l'administration
- [ ] Détection d'anomalies de session (UEBA) branchée sur la révocation automatique

Voir aussi : `cibles/api.md` (BOLA/BOPLA/BFLA détaillés), `cibles/ia.md` (identité des agents, MCP), `cibles/mobile.md` (biométrie liée à une clé), axe 6 (stockage des clés), axe 7 (journalisation des événements d'authentification).
