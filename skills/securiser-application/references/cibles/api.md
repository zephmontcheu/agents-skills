# Cible — API (REST, GraphQL, gRPC, webhooks, WebSocket)

> Périmètre : API publiques, partenaires (B2B) et internes ; backends de SPA et d'applications mobiles ; API GraphQL ; services gRPC ; webhooks entrants et sortants ; WebSocket / Server-Sent Events.
> Référentiels : OWASP API Security Top 10 (2023), ASVS 5.0 V4 (API et services web), V8 (Autorisation), V9 (Jetons), V10 (OAuth/OIDC) · OpenAPI 3.x.
> Lire avec : axe 1 (passerelle, WAAP, débit), axe 3 (jetons, autorisation). Ce fichier détaille ce qui est **propre aux API**.

## Sommaire
1. Inventaire et contrat : savoir ce qu'on expose (API9)
2. Authentification des appelants (API2)
3. Autorisation au niveau objet — BOLA (API1)
4. Autorisation au niveau propriété — BOPLA (API3)
5. Autorisation au niveau fonction — BFLA (API5)
6. Consommation de ressources (API4) et flux métier sensibles (API6)
7. SSRF (API7) et consommation d'API tierces (API10)
8. Configuration (API8) et format d'erreur
9. Passerelle API et WAAP : qui fait quoi
10. GraphQL
11. gRPC
12. Webhooks
13. WebSocket et flux temps réel
14. Synthèse par axe pour une API
15. Vérification : suite de tests de sécurité d'API
16. Checklist API par palier

---

## 1. Inventaire et contrat : savoir ce qu'on expose (API9)

À faire :
- **Contrat OpenAPI 3.x (ou schéma GraphQL / fichiers `.proto`) comme source de vérité**, versionné avec le code, généré ou vérifié en CI (le code et le contrat ne doivent pas diverger).
- Chaque opération déclare : authentification requise, scopes, rôles, schéma d'entrée strict (`additionalProperties: false`, `maxLength`, `maximum`, `enum`, `format`), schéma de sortie, codes d'erreur.
- **Inventaire des versions et environnements** : `v1` dépréciée encore en ligne, API de préprod exposée, endpoints de debug, anciennes routes mobiles. Calendrier de dépréciation (`Deprecation` et `Sunset` headers), puis extinction réelle.
- **Découverte des API fantômes** : comparer les routes vues dans les journaux de la passerelle/WAAP au contrat ; toute route non documentée est fermée ou documentée.
- Ne pas exposer la documentation interactive (Swagger UI, GraphiQL, Playground) en production publique sans nécessité.

## 2. Authentification des appelants (API2)

| Appelant | Mécanisme recommandé |
|---|---|
| Navigateur (SPA) | Cookie de session via BFF (axe 3 §6) |
| Application mobile / desktop | Jeton d'accès OAuth 2.1 (Authorization Code + PKCE), courte durée, idéalement DPoP |
| Service interne | mTLS (SPIFFE) ou jeton Client Credentials d'audience restreinte |
| Partenaire B2B | OAuth Client Credentials avec `private_key_jwt` ou mTLS (RFC 8705) ; liste d'IP en complément, jamais seule |
| Intégration simple / faible enjeu | Clé d'API : préfixée, stockée hachée, scopée, expirante, révocable, rattachée à un propriétaire |

Règles :
- Validation complète du jeton dans **chaque** service (axe 3 §7) : algorithme en liste blanche, signature, `iss`, `aud` = cette API, `exp`, scopes.
- Les endpoints d'authentification (`/token`, `/login`, `/password-reset`, `/otp`) ont une limitation de débit dédiée et stricte.
- Pas de jeton dans l'URL ; pas de clé d'API dans le code client distribué.
- Réponses `401` avec `WWW-Authenticate` correct ; ne pas distinguer « utilisateur inconnu » de « mauvais secret ».

## 3. Autorisation au niveau objet — BOLA (API1)

La faille d'API la plus répandue : un utilisateur authentifié remplace un identifiant (`/factures/1042` → `/factures/1043`) et accède à l'objet d'un autre. La passerelle valide le jeton mais **seule la couche métier connaît le propriétaire**.

Patron recommandé : un **dépôt (repository) qui exige le contexte d'appel** et filtre toujours par périmètre.

```ts
// TypeScript — l'accès aux données ne peut pas se faire sans contexte d'autorisation
type Ctx = { userId: string; tenantId: string; roles: string[] };

class FacturesRepo {
  constructor(private db: Db) {}
  async lire(ctx: Ctx, id: string) {
    const f = await this.db.facture.findFirst({ where: { id, tenantId: ctx.tenantId } });
    if (!f || !(await peut(ctx, "facture:lire", f))) throw new NotFound();   // 404, pas 403
    return f;
  }
  async lister(ctx: Ctx, page: Pagination) {
    return this.db.facture.findMany({
      where: { tenantId: ctx.tenantId, ...(ctx.roles.includes("comptable") ? {} : { auteurId: ctx.userId }) },
      take: Math.min(page.limite, 100), cursor: page.curseur,
    });
  }
}
```

Points clés :
- Contrôle sur **toutes** les opérations : lecture, liste, mise à jour, suppression, export, sous-ressources (`/factures/{id}/pieces/{pieceId}` : vérifier que la pièce appartient bien à la facture **et** que la facture appartient à l'appelant).
- Identifiants dans le corps, les en-têtes, les paramètres GraphQL et les messages asynchrones sont concernés aussi.
- Opérations en masse (`POST /batch`, `ids=1,2,3`) : vérifier chaque élément.
- Tests automatisés à deux utilisateurs/deux tenants (§15) dans la CI.

## 4. Autorisation au niveau propriété — BOPLA (API3)

Fusion de l'exposition excessive de données et du mass assignment.

À faire :
- **DTO d'entrée** par opération et par rôle, en liste blanche ; jamais `Model.update(req.body)`.
- **DTO de sortie** : ne renvoyer que les champs prévus pour ce rôle (pas de sérialisation automatique de l'entité complète avec `passwordHash`, `internalNotes`, `isAdmin`, `stripeCustomerId`).
- Validation de schéma qui **rejette les champs inconnus**.

```python
from pydantic import BaseModel, ConfigDict, Field

class ProfilMaj(BaseModel):                     # ce que l'utilisateur a le droit de modifier
    model_config = ConfigDict(extra="forbid")   # "role", "tenant_id", "credit" → 422
    nom: str = Field(min_length=1, max_length=100)
    langue: str = Field(pattern=r"^[a-z]{2}$")

class ProfilPublic(BaseModel):                  # ce qui sort de l'API
    id: str
    nom: str
    langue: str
```

- Le filtrage des champs ne se fait **jamais** côté client (« l'application n'affiche pas ce champ » ne compte pas).

## 5. Autorisation au niveau fonction — BFLA (API5)

À faire :
- Fonctions d'administration sur des routes ou un service séparés, avec contrôle de rôle explicite et refus par défaut.
- Méthodes HTTP : vérifier l'autorisation **par méthode** (un utilisateur qui peut `GET /users/{id}` ne peut pas forcément `DELETE`).
- Ne pas se fier au chemin (`/admin/…`) seul : une route `/api/users/{id}/promote` est aussi une fonction d'administration.
- Test : la matrice rôles × opérations du contrat OpenAPI est vérifiée automatiquement.

## 6. Consommation de ressources (API4) et flux métier sensibles (API6)

Consommation :
- **Pagination obligatoire** avec plafond (ex. `limit ≤ 100`), pagination par curseur pour les grands ensembles.
- Taille maximale de requête, nombre maximal d'éléments par tableau, longueur des chaînes, profondeur JSON.
- **Délais** (timeouts) côté serveur sur chaque requête et chaque appel aval ; annulation propagée.
- Limitation de débit par identité (jeton/clé) **et** par opération coûteuse (export, recherche plein texte, génération, envoi d'e-mail/SMS, appel à un LLM).
- Quotas et plafonds de coût pour les opérations facturées (SMS, appels LLM, stockage).
- Téléversements : taille, nombre, type.

Flux métier sensibles (automatisation abusive de fonctions légitimes : achat de stock limité, réservation, création de comptes, parrainage, avis, envoi d'OTP) :
- Identifier ces flux dans le modèle de menaces ; limites par compte, par appareil, par moyen de paiement ; signaux anti-bot (axe 1 §5) ; attestation d'appareil côté mobile (axe 2 §8) ; délais ou files d'attente ; vérification humaine pour les cas suspects.

## 7. SSRF (API7) et consommation d'API tierces (API10)

SSRF : toute fonctionnalité où l'API récupère une URL fournie (webhook configurable, import, aperçu, avatar par URL) suit l'axe 1 §7 : proxy sortant isolé, vérification de l'IP après résolution, schémas limités, pas de redirection non revalidée, IMDS bloqué, taille et délai bornés.

Consommation d'API tierces (on fait souvent plus confiance aux données d'un partenaire qu'à celles d'un utilisateur) :
- Valider les réponses tierces par schéma comme une entrée utilisateur ; encoder en sortie.
- TLS vérifié, délais, disjoncteur (circuit breaker), limites de taille.
- Ne pas suivre aveuglément les redirections d'un tiers.
- Secrets d'intégration dans un coffre, scopes minimaux chez le tiers.
- Inventaire des intégrations et de leurs données (RGPD, risque tiers).

## 8. Configuration (API8) et format d'erreur

- CORS fermé par défaut, liste blanche exacte (axe 2 §7).
- Méthodes et types de contenu acceptés limités par route ; `415` sur un `Content-Type` inattendu.
- En-têtes de réponse API : `Content-Type: application/json; charset=utf-8`, `X-Content-Type-Options: nosniff`, `Cache-Control: no-store` pour les données personnelles, `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'`.
- **Erreurs au format RFC 9457 (Problem Details)** sans détail interne :

```json
{ "type": "https://api.exemple.fr/erreurs/validation", "title": "Requête invalide",
  "status": 422, "detail": "Le champ 'langue' est invalide.", "instance": "/profil", "trace_id": "4bf92f35…" }
```
- TLS 1.3, HSTS sur le domaine d'API, pas d'HTTP en clair même en redirection pour les clients non navigateurs (refuser plutôt).

## 9. Passerelle API et WAAP : qui fait quoi

Une passerelle standard ne couvre pleinement que 2 ou 3 risques du Top 10 API.

| Risque | Passerelle | WAAP | Application |
|---|---|---|---|
| API1 BOLA | — | Détection d'énumération | **Contrôle** |
| API2 Authentification | Validation du jeton | Credential stuffing, bots | Validation du jeton (redondante) |
| API3 BOPLA | Validation de schéma entrée | Détection de fuite de champs sensibles | **DTO entrée/sortie** |
| API4 Ressources | Débit, taille | DDoS L7 | Pagination, délais, coûts |
| API5 BFLA | Routage par scope | — | **Contrôle par fonction** |
| API6 Flux sensibles | Quotas | **Anti-bot comportemental** | Règles métier |
| API7 SSRF | — | Signatures | **Proxy sortant / validation** |
| API8 Configuration | TLS, CORS, en-têtes | Signatures | Configuration |
| API9 Inventaire | Catalogue | **Découverte des API fantômes** | Contrat versionné |
| API10 Consommation | — | — | **Validation des réponses tierces** |

Dès qu'une API manipule des données personnelles authentifiées ou de l'argent : passerelle **et** WAAP **et** contrôles applicatifs.

## 10. GraphQL

Un point d'entrée unique (`POST /graphql`) accepte des requêtes arbitraires imbriquées qui contournent les limiteurs HTTP classiques. Durcissement :

1. **Introspection désactivée en production** (et suggestions de champs « Did you mean… » désactivées).
2. **Requêtes persistées / liste blanche** (« trusted documents ») pour les clients maîtrisés : le serveur n'exécute que des requêtes enregistrées au build. Ne pas confondre avec les requêtes persistées **automatiques** (APQ), qui n'apportent aucune sécurité si le serveur accepte d'enregistrer toute nouvelle requête.
3. **Limites** : profondeur (ex. 7–10), complexité/coût par champ (les listes coûtent `limite × coût de l'enfant`), nombre d'alias, nombre d'opérations par requête groupée (batching), taille de la requête, délai d'exécution.
4. **Autorisation dans chaque résolveur** (ou via directives de schéma / couche de permissions type graphql-shield, Pothos scope auth), y compris sur les champs imbriqués et les relations (`facture { client { cartes } }`) — c'est là que se cachent les BOLA GraphQL.
5. Ne **jamais** filtrer le corps brut par expressions régulières (déjoué par alias, fragments, variables, encodage).
6. **DataLoader** pour éviter les N+1 (performance et déni de service), avec un cache **par requête** (jamais partagé entre utilisateurs).
7. Masquer les erreurs internes (`maskedErrors`), pas de piles en production.
8. Mutations : mêmes règles BOPLA (types `input` stricts).
9. Abonnements (subscriptions) sur WebSocket : authentification à la connexion **et** autorisation par événement (§13).

Exemple GraphQL Yoga (à adapter ; GraphQL Armor existe aussi pour Apollo Server) :
```ts
import { createYoga } from "graphql-yoga";
import { useDisableIntrospection } from "@graphql-yoga/plugin-disable-introspection";
import { usePersistedOperations } from "@graphql-yoga/plugin-persisted-operations";
import { EnvelopArmorPlugin } from "@escape.tech/graphql-armor";

const yoga = createYoga({
  schema,
  maskedErrors: true,                                   // pas de détails internes dans les erreurs
  plugins: [
    useDisableIntrospection(),
    usePersistedOperations({                            // seules les requêtes enregistrées au build passent
      getPersistedOperation: (hash) => operationsAutorisees[hash] ?? null,
      allowArbitraryOperations: false,
    }),
    EnvelopArmorPlugin({                                // garde-fous même pour les requêtes persistées
      maxDepth: { n: 8 }, costLimit: { maxCost: 5000 }, maxAliases: { n: 15 },
      maxDirectives: { n: 50 }, maxTokens: { n: 1000 }, blockFieldSuggestion: { enabled: true },
    }),
  ],
});
```
Vérifier les noms d'options dans la version installée des bibliothèques.

## 11. gRPC

- TLS obligatoire, mTLS entre services ; jamais `insecure` hors tests locaux.
- Authentification et autorisation dans des **intercepteurs** (unary + stream), avec autorisation par méthode (`/package.Service/Method`) et par objet dans le handler.
- **Réflexion serveur désactivée** en production publique.
- Taille maximale des messages (`MaxRecvMsgSize`), délais obligatoires côté client (deadlines) et respectés côté serveur, limites de flux concurrents, keepalive pour couper les connexions zombies.
- Validation des messages (protovalidate / buf validate) : un champ protobuf absent vaut la valeur par défaut (0, chaîne vide) — attention aux contrôles « si montant > 0 ».
- Passerelles gRPC-Web / JSON transcoding : appliquer les mêmes contrôles qu'une API REST.

## 12. Webhooks

**Entrants** (vous recevez) :
- Vérifier la **signature HMAC** (ou asymétrique) du fournisseur sur le **corps brut**, avec comparaison en temps constant.
- Vérifier l'**horodatage** signé (fenêtre ≤ 5 min) et l'identifiant d'événement pour rejeter les rejeux (idempotence).
- Ne pas faire confiance au contenu : récupérer l'état réel auprès de l'API du fournisseur pour les actions à enjeu (paiement confirmé, etc.).
- Répondre vite (2xx) et traiter en asynchrone.

```python
import hmac, hashlib, time
def verifier_webhook(corps: bytes, horodatage: str, signature: str, secret: bytes) -> bool:
    if abs(time.time() - int(horodatage)) > 300:
        return False
    attendu = hmac.new(secret, f"{horodatage}.".encode() + corps, hashlib.sha256).hexdigest()
    return hmac.compare_digest(attendu, signature)
```

**Sortants** (vous envoyez vers des URL de clients) : protections SSRF complètes (axe 1 §7), signature de chaque envoi avec un secret par abonnement, rotation des secrets, délais, nombre de tentatives borné, désactivation des points de terminaison en échec.

## 13. WebSocket et flux temps réel

- Authentification à l'ouverture (cookie de session + vérification de l'en-tête `Origin` en liste blanche contre le Cross-Site WebSocket Hijacking, ou jeton à usage unique de courte durée) ; pas de jeton longue durée dans l'URL.
- **Autorisation par message et par canal** (abonnement à `facture:1043` → vérifier comme un GET).
- Réévaluer périodiquement : une session révoquée doit fermer les connexions ouvertes.
- Limites : taille des messages, débit par connexion, nombre de connexions par utilisateur, délais d'inactivité.
- Validation de schéma de chaque message entrant.

## 14. Synthèse par axe pour une API

| Axe | Spécificités API essentielles |
|---|---|
| 1 Périmètre | Passerelle + WAAP, débit par identité et par opération, découverte d'API fantômes, egress maîtrisé |
| 2 Client/app | CORS strict, erreurs RFC 9457 sans détail, en-têtes API, échec fermé |
| 3 Identité | Jetons validés partout, BOLA/BOPLA/BFLA dans la couche service, mTLS/DPoP pour les clients sensibles |
| 4 Code | Contrat OpenAPI/proto/GraphQL en CI, validation stricte, tests BOLA automatisés, DAST d'API (ZAP API scan) |
| 5 Exécution | Services Restricted, isolation des traitements d'URL/fichiers, délais |
| 6 Données | DTO de sortie minimaux, `no-store`, rien de sensible dans les URL, chiffrement champ des données restreintes |
| 7 Détection | Journaux de refus d'autorisation, alertes d'énumération, inventaire des versions, security.txt |

## 15. Vérification : suite de tests de sécurité d'API

À automatiser dans la CI (tests d'intégration) :

| Test | Attendu |
|---|---|
| Sans jeton / jeton expiré / signature altérée / `aud` d'une autre API / `alg: none` | 401 |
| Utilisateur A sur chaque ressource de B (GET, PUT, PATCH, DELETE, sous-ressources, export) | 404 (ou 403) |
| Tenant 1 sur ressources du tenant 2 | 404 |
| Utilisateur standard sur chaque opération d'administration | 403 |
| Corps avec champs non prévus (`role`, `tenantId`, `prix`) | 422 ou champs ignorés, jamais appliqués |
| Réponse d'un profil | Ne contient aucun champ hors DTO (hash, notes internes) |
| `limit=100000` | Plafonné ou 400 |
| N+1 requêtes sur un endpoint limité | 429 + `Retry-After` |
| GraphQL : requête d'introspection en prod / profondeur 20 / 1000 alias / requête non persistée | Refusées |
| Webhook sans signature / horodatage vieux de 10 min / rejoué | Refusé |
| URL de webhook ou d'import vers `127.0.0.1`, `169.254.169.254`, `[::1]`, nom DNS résolvant en privé | Refusée |
| Erreur provoquée | Réponse RFC 9457 sans pile ni requête SQL |

Outils : OWASP ZAP (`zap-api-scan.py -t openapi.yaml -f openapi`), Schemathesis (tests de propriété à partir d'OpenAPI/GraphQL), tests maison à deux comptes, InQL / graphql-cop pour GraphQL (en préprod).

## 16. Checklist API par palier

**Palier 1**
- [ ] Contrat OpenAPI/schéma/proto à jour et vérifié en CI ; inventaire des versions exposées
- [ ] Validation de jeton complète dans chaque service
- [ ] Contrôle BOLA dans la couche service, tests à deux comptes en CI
- [ ] DTO d'entrée stricts (champs inconnus rejetés) et DTO de sortie minimaux
- [ ] Pagination plafonnée, tailles maximales, délais, limitation de débit sur l'authentification
- [ ] Erreurs génériques au format Problem Details ; CORS fermé ou en liste blanche
- [ ] Webhooks entrants signés et horodatés

**Palier 2**
- [ ] Passerelle + WAAP conscient du schéma, découverte des API fantômes
- [ ] GraphQL : introspection off, requêtes persistées, limites de profondeur/coût/alias, autorisation par résolveur
- [ ] gRPC : mTLS, intercepteurs d'autorisation, réflexion off, deadlines
- [ ] Protection des flux métier sensibles (anti-bot, limites par compte)
- [ ] Schemathesis/ZAP API scan à chaque release
- [ ] Dépréciation et extinction effectives des anciennes versions

**Palier 3**
- [ ] Jetons liés (DPoP ou mTLS) pour les clients publics et les partenaires
- [ ] Autorisation externalisée (OPA/Cedar ou ReBAC) avec journal des décisions
- [ ] Détection comportementale des attaques de logique métier
- [ ] Revue manuelle des nouveaux flux sensibles et pentest API ciblé
