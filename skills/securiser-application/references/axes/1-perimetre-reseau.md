# Axe 1 — Périmètre et réseau

> Objectif : qu'aucun paquet n'atteigne l'application sans avoir été filtré, absorbé ou authentifié, et qu'une compromission d'un composant ne donne pas accès au reste du réseau.
> Actifs concernés : services exposés sur Internet, API, infrastructures cloud et hybrides, accès d'administration.
> Risques couverts : DDoS L3/L4/L7, scraping et bots, credential stuffing, exploitation de ports exposés, mouvements latéraux, SSRF vers les métadonnées cloud, prise de contrôle de sous-domaines.
> Correspondances : OWASP A01 (SSRF absorbé), A02 (mauvaise configuration) · API4, API6, API7, API8 · CIS Controls 4, 12, 13 · NIST SP 800-207 (Zero Trust).

## Sommaire
1. Principes directeurs
2. Inventaire de la surface exposée (à faire en premier)
3. Absorption DDoS et protection de l'origine
4. WAF / WAAP et passerelle API
5. Limitation de débit et anti-bot
6. DNS, domaines et certificats exposés
7. Filtrage sortant (egress) et SSRF réseau
8. Segmentation, micro-segmentation et trafic Est-Ouest
9. Accès d'administration : ZTNA, bastion, fin des ports ouverts
10. Cloud : groupes de sécurité, endpoints privés, IMDS
11. Vérification
12. Pièges fréquents
13. Checklist par palier

---

## 1. Principes directeurs

- **Le réseau n'est pas une preuve de confiance.** Un appel venant de « l'intérieur » est authentifié et autorisé comme un appel externe (Zero Trust, NIST SP 800-207 : chaque ressource est protégée individuellement, chaque flux est chiffré et authentifié, l'accès est accordé par session au moindre privilège).
- **Refus par défaut** sur tous les filtres : groupes de sécurité, NetworkPolicy, pare-feu, egress. On ouvre explicitement ce qui est nécessaire, on documente pourquoi.
- **Absorber en amont, filtrer au plus près.** Le volumétrique (L3/L4) se traite dans un réseau Anycast de nettoyage avant d'atteindre l'origine ; la logique applicative (L7) se filtre au WAF/passerelle puis dans l'application.
- **Le périmètre ne remplace jamais l'autorisation applicative.** Un WAF ou une passerelle ne connaît pas la propriété d'un objet (BOLA) : ce contrôle reste dans le code (axe 3, cible API).
- **Contenir le rayon d'impact.** Chaque segment est dimensionné pour qu'un composant compromis ne voie que ce dont il a besoin.

## 2. Inventaire de la surface exposée (à faire en premier)

Avant toute mesure, dresser la liste de ce qui est joignable. Sans inventaire, les « API fantômes » et les environnements oubliés restent ouverts.

À faire :
- Lister tous les noms DNS publics (zone DNS, journaux Certificate Transparency via crt.sh, sous-domaines des environnements de test).
- Lister les IP publiques par compte cloud (load balancers, IP élastiques, instances avec IP publique, buckets/stockages publics, fonctions avec URL publique).
- Lister les ports exposés : `nmap -Pn -sV --top-ports 1000 <ip>` uniquement sur ses propres actifs, ou les outils de posture du fournisseur (AWS Security Hub / Inspector, GCP Security Command Center, Azure Defender for Cloud, Prowler).
- Pour chaque point d'entrée, noter : propriétaire, environnement (prod/staging/dev), authentification exigée, données accessibles, protection en amont (CDN/WAF ou non).
- Marquer comme **critique** : toute interface d'administration, base de données, cache (Redis, Memcached), moteur de recherche (Elasticsearch/OpenSearch), tableau de bord (Kibana, Grafana), API Kubernetes, port Docker (2375/2376) exposé sur Internet. Ces services ne doivent jamais être publics.

Livrable attendu : un tableau « point d'entrée → protection » maintenu dans le dépôt (ou l'outil d'inventaire) et revu à chaque mise en production qui ajoute une route publique.

## 3. Absorption DDoS et protection de l'origine

Les attaques volumétriques record de 2025–2026 dépassent 30 Tbps et durent souvent quelques dizaines de secondes : aucune limitation de débit sur l'origine ne les absorbe. Il faut un réseau de nettoyage en amont.

À faire :
- Placer tous les services publics derrière un fournisseur Anycast avec scrubbing (Cloudflare, Akamai, Fastly, AWS Shield Advanced + CloudFront, Google Cloud Armor, Azure DDoS Protection).
- **Masquer et verrouiller l'origine** — sinon l'attaquant contourne le CDN en visant l'IP réelle :
  - n'accepter sur l'origine que le trafic du fournisseur : liste d'IP publiée et mise à jour automatiquement, ou mieux une connexion authentifiée (Authenticated Origin Pulls en mTLS, tunnel sortant type Cloudflare Tunnel, origin access control pour un bucket) ;
  - changer l'IP d'origine si elle a déjà été publique (elle reste dans les historiques DNS) ;
  - vérifier que les enregistrements DNS hors CDN (mail, FTP, sous-domaines techniques) ne révèlent pas l'IP de l'origine.
- Activer la protection L7 (challenge adaptatif, règles par taux) côté fournisseur pour les routes coûteuses (recherche, login, export, génération).
- Prévoir un **mode dégradé** : pages statiques en cache, désactivation des fonctions coûteuses, file d'attente virtuelle.
- Rédiger le runbook DDoS : qui contacte le fournisseur, quels seuils, comment basculer en mode « sous attaque ».

Exemple — n'accepter que le CDN sur nginx (liste générée par un job planifié) :

```nginx
# /etc/nginx/conf.d/cdn-only.conf — régénéré quotidiennement depuis la liste publiée du fournisseur
geo $from_cdn {
    default 0;
    include /etc/nginx/cdn-ranges.conf;   # lignes "173.245.48.0/20 1;"
}
server {
    listen 443 ssl;
    if ($from_cdn = 0) { return 444; }    # ferme la connexion sans réponse
    real_ip_header CF-Connecting-IP;      # n'utiliser l'en-tête d'IP client QUE si la requête vient du CDN
    include /etc/nginx/cdn-set-real-ip.conf;
}
```

Point d'attention : l'en-tête d'IP client (`X-Forwarded-For`, `CF-Connecting-IP`) n'est fiable que s'il est posé par un proxy de confiance. Ne jamais faire confiance à `X-Forwarded-For` reçu directement d'Internet pour la limitation de débit ou les journaux.

## 4. WAF / WAAP et passerelle API

Une passerelle API standard ne traite pleinement que deux ou trois des dix risques de l'OWASP API Top 10 (authentification du jeton, débit, routage). Dès que l'API manipule des données utilisateur authentifiées ou des flux financiers, ajouter une couche WAAP (Web Application and API Protection).

Répartition des responsabilités :

| Couche | Fait | Ne fait pas |
|---|---|---|
| CDN / anti-DDoS | Absorbe L3/L4, cache, TLS en bordure | Comprendre la logique métier |
| WAF / WAAP | Signatures d'attaque (OWASP CRS), analyse JSON/XML/GraphQL, découverte d'API fantômes, bots, DDoS L7 | Vérifier la propriété d'un objet |
| Passerelle API | Validation du jeton (signature, `iss`, `aud`, `exp`), quotas, routage, validation de schéma OpenAPI | Autorisation fine par objet |
| Application | Autorisation par objet et par fonction, règles métier | — |

À faire :
- Déployer le WAF en **mode détection** d'abord (2 à 4 semaines), analyser les faux positifs, créer les exclusions ciblées (par route et par paramètre, jamais globales), puis passer en **blocage**.
- Avec ModSecurity/Coraza + OWASP Core Rule Set : démarrer en paranoia level 1, seuil d'anomalie entrant 5 ; monter en PL2 pour les applications sensibles après réglage.
- Activer la validation de schéma (OpenAPI 3) sur la passerelle : rejet des champs inconnus (`additionalProperties: false`), types, tailles maximales, énumérations. Cela bloque une partie du mass assignment (BOPLA).
- Valider le jeton à la passerelle **et** dans le service (défense en profondeur, et parce que du trafic interne peut contourner la passerelle).
- Limiter la taille des corps de requête par route (ex. 1 Mo par défaut, plus uniquement sur les routes d'upload).
- Normaliser avant d'inspecter (décodage URL, Unicode) — sinon les signatures sont contournées.
- Activer la découverte d'API (WAAP ou analyse des journaux de la passerelle) et comparer au contrat OpenAPI : toute route observée non documentée est une API fantôme à fermer ou à documenter.

## 5. Limitation de débit et anti-bot

Objectif : empêcher l'abus automatisé (credential stuffing, scraping, création de comptes en masse, énumération, épuisement de ressources coûteuses).

Conception des limites :
- **Clés de limitation multiples** : par IP (grossier), par compte, par jeton/clé d'API, par identifiant cible (ex. tentatives de connexion sur un même e-mail, depuis n'importe quelle IP), par route.
- **Algorithme** : token bucket ou sliding window ; stockage partagé (Redis) si plusieurs instances.
- **Valeurs de départ** (à ajuster sur les métriques réelles) : login 5 à 10 essais / 15 min par compte + 100 / heure par IP ; réinitialisation de mot de passe 3 / heure par compte ; création de compte 5 / heure par IP ; routes de lecture standard 100 à 1000 / min par utilisateur.
- **Réponse** : `429 Too Many Requests` + `Retry-After`. Pour la connexion, préférer un ralentissement progressif et un challenge plutôt qu'un verrouillage dur (qui permet de bloquer la victime).
- **Flux métier sensibles** (API6) : achat de stock limité, réservation, envoi de SMS/OTP (fraude au trafic SMS), parrainage. Les protéger par limite par compte + preuve d'humanité + signaux d'appareil.

Exemple nginx :

```nginx
limit_req_zone $binary_remote_addr zone=login_ip:10m rate=10r/m;
limit_req_zone $http_authorization zone=api_token:20m rate=600r/m;
server {
    location = /auth/login { limit_req zone=login_ip burst=5 nodelay; limit_req_status 429; proxy_pass http://app; }
    location /api/        { limit_req zone=api_token burst=50;        limit_req_status 429; proxy_pass http://app; }
}
```

Anti-bot moderne :
- Les bots avancés font tourner les IP résidentielles et imitent les en-têtes HTTP. Les signaux robustes combinent : **empreinte TLS (JA4)** et HTTP/2, **ASN** (un datacenter n'est pas un FAI grand public), réputation IP, cohérence user-agent ↔ empreinte, comportement (vitesse, séquence de pages).
- Utiliser le module bot du CDN/WAAP plutôt que réinventer. Réserver les challenges visibles aux cas suspects pour préserver l'expérience utilisateur et l'accessibilité.
- Ne jamais baser une décision de sécurité sur un contrôle purement client (JavaScript de détection seul) : il doit produire un jeton vérifié côté serveur.

## 6. DNS, domaines et certificats exposés

À faire :
- **Verrou registrar** (registry lock) sur les domaines principaux, MFA résistante au phishing sur le compte du registrar et du fournisseur DNS.
- **DNSSEC** sur les zones si le fournisseur le gère automatiquement.
- **Enregistrements CAA** limitant les autorités de certification autorisées : `exemple.fr. CAA 0 issue "letsencrypt.org"` (+ `iodef` pour être alerté).
- **Surveillance Certificate Transparency** : alerte sur tout certificat émis pour vos domaines non demandé par vous.
- **Sous-domaines pendants** (subdomain takeover) : supprimer tout CNAME pointant vers une ressource cloud supprimée (bucket, app PaaS, CDN). Contrôle automatisé dans la CI de la zone DNS.
- **E-mail** (le domaine sert aussi au phishing contre vos clients) : SPF strict, DKIM, DMARC en `p=reject` après une phase `p=none` avec rapports, MTA-STS.
- Certificats publics : automatisation ACME obligatoire (la durée maximale passe à 100 jours le 15 mars 2027 puis 47 jours le 15 mars 2029) — détail dans l'axe 6.

## 7. Filtrage sortant (egress) et SSRF réseau

Une application compromise ou trompée (SSRF, OWASP A01:2025 qui absorbe l'ancien A10:2021) utilise ses propres sorties réseau pour exfiltrer ou atteindre des services internes.

À faire :
- **Refus par défaut en sortie** pour les workloads : n'autoriser que les destinations nécessaires (API partenaires, registres, KMS). Moyens : NetworkPolicy egress Kubernetes, groupes de sécurité sortants, proxy sortant (Squid, Envoy, passerelle NAT avec pare-feu FQDN : AWS Network Firewall, Azure Firewall, Cloud NGFW).
- **Métadonnées cloud** : imposer IMDSv2 (AWS, jeton de session obligatoire) avec `HttpPutResponseHopLimit=1` pour les conteneurs ; bloquer `169.254.169.254` et `fd00:ec2::254` depuis les pods qui n'en ont pas besoin ; sur GCP, exiger l'en-tête `Metadata-Flavor` (natif) et utiliser Workload Identity.
- Quand l'application doit appeler des URL fournies par l'utilisateur (webhooks, import d'URL, aperçus de liens) :
  - passer par un **proxy sortant dédié** isolé du réseau interne ;
  - résoudre le DNS puis vérifier l'IP **après résolution** (bloquer RFC 1918, loopback, link-local, ULA IPv6, `0.0.0.0`, adresses IPv4 mappées IPv6) et se connecter à cette IP vérifiée (contre le DNS rebinding) ;
  - interdire les redirections ou les revalider à chaque saut ; limiter les schémas à `https` ;
  - borner taille de réponse et délai.

## 8. Segmentation, micro-segmentation et trafic Est-Ouest

À faire :
- Séparer au minimum : bordure (load balancers), applicatif, données, administration, CI/CD. Les bases de données ne sont joignables que depuis les services qui les utilisent.
- Séparer les environnements (prod / préprod / dev) dans des comptes ou projets cloud distincts, sans peering réseau par défaut.
- **Kubernetes** : une NetworkPolicy « deny-all » par namespace, puis des autorisations explicites :

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata: { name: default-deny, namespace: paiement }
spec:
  podSelector: {}
  policyTypes: [Ingress, Egress]
---
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata: { name: api-vers-db, namespace: paiement }
spec:
  podSelector: { matchLabels: { app: postgres } }
  policyTypes: [Ingress]
  ingress:
  - from: [{ podSelector: { matchLabels: { app: api-paiement } } }]
    ports: [{ protocol: TCP, port: 5432 }]
```

  Ne pas oublier d'autoriser l'egress DNS (port 53 vers kube-dns) après le deny-all, sinon tout casse.
- **Politiques L7 et identité** : avec Cilium (politiques HTTP/gRPC par méthode et chemin) ou un maillage de services (Istio, Linkerd) qui donne à chaque workload une identité SPIFFE et chiffre le trafic interne en mTLS automatique. Préférer les politiques fondées sur l'identité du workload à celles fondées sur l'IP (instable dans Kubernetes).
- Hors Kubernetes : micro-segmentation via groupes de sécurité référencés par groupe (et non par plage d'IP), ou solution de micro-segmentation hôte.

## 9. Accès d'administration : ZTNA, bastion, fin des ports ouverts

Un VPN classique place l'utilisateur dans un segment interne où des identifiants volés suffisent à la reconnaissance latérale. Le ZTNA (souvent dans une offre SASE/SSE) n'expose que l'application demandée, pour la session, si la posture du poste est conforme (disque chiffré, correctifs, EDR actif).

À faire :
- **Aucun port d'administration public** : SSH (22), RDP (3389), WinRM, consoles web d'admin, ports de bases de données. Accès via ZTNA (Cloudflare Access, Zscaler Private Access, Tailscale, Google IAP, Azure Bastion, AWS Systems Manager Session Manager).
- Accès conditionné à : identité forte (passkey/FIDO2), appareil géré et conforme, durée limitée, approbation pour la production (accès « juste à temps »).
- Enregistrer les sessions d'administration (axe 7).
- Le VPN reste acceptable pour une petite équipe stable, peu d'applications internes, sans prestataires, avec MFA résistante au phishing déjà appliquée. Dans ce cas : split tunneling désactivé pour l'admin, segment VPN qui n'atteint que les bastions.
- Prestataires externes : jamais d'accès réseau large ; accès applicatif ZTNA nominatif, expirant automatiquement.

## 10. Cloud : groupes de sécurité, endpoints privés, IMDS

À faire :
- Interdire `0.0.0.0/0` en entrée sauf sur les load balancers publics (443, éventuellement 80 pour redirection). Règle de détection en continu (CSPM : Prowler, Security Hub, Defender for Cloud, Wiz…).
- Stockage objet : blocage de l'accès public au niveau du compte (S3 Block Public Access, équivalents GCP/Azure) ; diffusion publique uniquement via CDN avec contrôle d'accès à l'origine.
- Services managés (bases, KMS, registres, stockage) : **endpoints privés** (PrivateLink, Private Service Connect, Private Endpoint) plutôt qu'accès Internet.
- Bases de données managées : pas d'IP publique, TLS imposé, authentification IAM quand disponible.
- Journaux de flux (VPC Flow Logs) activés sur les segments sensibles et envoyés au SIEM (axe 7).
- Infrastructure as Code obligatoire pour le réseau ; toute modification manuelle est détectée comme dérive (axe 4 : scan IaC ; axe 7 : CSPM).

## 11. Vérification

| Contrôle | Comment vérifier |
|---|---|
| Origine non joignable en direct | `curl -sk --resolve exemple.fr:443:<IP_origine> https://exemple.fr/` doit échouer ou être refusé |
| Aucun port d'admin public | Scan externe de ses propres IP ; règle CSPM « security group ouvert au monde » à zéro |
| Limitation de débit | Script envoyant N+1 requêtes sur `/auth/login` → 429 attendu ; tester aussi par compte depuis plusieurs IP |
| WAF actif | Requête de test inoffensive contenant une charge classique (ex. `?q=<script>`) en préprod → bloquée/journalisée |
| Egress fermé | Depuis un pod : `curl -m 5 https://example.com` doit échouer s'il n'est pas autorisé ; `curl -m 3 http://169.254.169.254/` doit échouer |
| Sous-domaines pendants | Résolution de tous les CNAME de la zone, alerte si la cible n'existe plus |
| NetworkPolicy effective | `kubectl exec` depuis un pod non autorisé vers la base → timeout |
| CAA / DMARC | `dig CAA exemple.fr`, `dig TXT _dmarc.exemple.fr` |

## 12. Pièges fréquents

- Protéger le site principal par CDN mais laisser l'API, l'admin ou la préprod exposées en direct.
- Faire confiance à `X-Forwarded-For` reçu directement : contournement trivial de la limitation de débit et pollution des journaux.
- WAF en mode détection « temporaire » depuis deux ans, sans personne qui lit les alertes.
- Exclusions WAF globales pour faire taire un faux positif sur un seul paramètre.
- NetworkPolicy deny-all appliquée sans autoriser le DNS → incident de production, puis suppression de toute la politique.
- Bloquer l'egress dans Kubernetes mais laisser les nœuds avec un rôle IAM permissif accessible via l'IMDS.
- Considérer le VPN comme une frontière de confiance : un poste compromis connecté au VPN voit tout le segment.
- Limiter le débit uniquement par IP alors que le credential stuffing utilise des milliers d'IP résidentielles : limiter aussi par compte ciblé.

## 13. Checklist par palier

**Palier 1 — socle**
- [ ] Inventaire des points d'entrée publics tenu à jour
- [ ] Services publics derrière CDN/anti-DDoS, origine verrouillée
- [ ] WAF managé activé (règles de base) en blocage après période de détection
- [ ] Limitation de débit sur login, inscription, réinitialisation, OTP
- [ ] Aucun port d'admin ni de base de données exposé ; administration via ZTNA/bastion/session manager
- [ ] IMDSv2 imposé ; stockages non publics par défaut
- [ ] CAA, DMARC, verrou registrar

**Palier 2 — industrialisation**
- [ ] WAAP conscient des schémas OpenAPI/GraphQL, découverte des API fantômes
- [ ] Anti-bot (JA4 + ASN + réputation) sur les flux sensibles
- [ ] NetworkPolicy deny-all + autorisations explicites dans chaque namespace
- [ ] Egress filtré par FQDN ; proxy dédié pour les URL fournies par l'utilisateur
- [ ] ZTNA avec posture d'appareil pour tous les accès internes et prestataires
- [ ] Endpoints privés pour les services managés ; flow logs vers SIEM
- [ ] Surveillance Certificate Transparency et sous-domaines pendants

**Palier 3 — haute criticité**
- [ ] Maillage de services avec identités SPIFFE et mTLS partout, politiques L7 par identité
- [ ] Accès admin juste-à-temps avec approbation et enregistrement de session
- [ ] Exercices DDoS réguliers avec le fournisseur, mode dégradé testé
- [ ] Détection d'anomalies réseau (NDR / eBPF) corrélée au SIEM (axes 5 et 7)

Voir aussi : axe 3 (identité des workloads), axe 5 (isolation et eBPF), axe 6 (TLS/mTLS), cible `api` (passerelle, GraphQL), cible `web` (en-têtes, CORS).
