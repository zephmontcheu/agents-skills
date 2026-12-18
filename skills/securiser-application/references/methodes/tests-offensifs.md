# Méthode — Validation offensive (pentest, VDP, bug bounty, purple team, BAS, red team)

> Utilisée par : axe 7 §7, `--mode audit` (pour recommander le bon exercice), conformités (PCI DSS 11.4, DORA TLPT). Les scanners ne découvrent ni les failles de logique métier originales ni les combinaisons créatives de vulnérabilités : seule une validation offensive prouve que les contrôles arrêtent réellement des attaques. Ce fichier décrit **quoi commander, quand et comment l'exploiter** ; il ne contient pas de techniques d'attaque.

## Sommaire
1. Les cinq exercices et la question à laquelle chacun répond
2. Séquencer selon la maturité
3. Préparer et cadrer un test d'intrusion
4. Divulgation coordonnée (VDP) et bug bounty
5. Purple team, BAS, red team et TLPT
6. Exploiter les résultats
7. Ce que l'agent peut faire lui-même (et ce qu'il ne fait pas)

---

## 1. Les cinq exercices et la question à laquelle chacun répond

| Exercice | Question | Cadence et modalité | Prérequis |
|---|---|---|---|
| **Test d'intrusion (pentest)** | Quelles vulnérabilités exploitables existent dans ce périmètre ? | Ponctuel : annuel, avant une sortie majeure ou après un changement significatif ; boîte noire, grise ou blanche | Périmètre défini ; c'est le **premier** exercice, avant tout red team |
| **VDP & bug bounty** | Des chercheurs externes peuvent-ils signaler en continu des failles inédites ? | Continu ; VDP via `/.well-known/security.txt` (RFC 9116), ou programme rémunéré à la faille | Processus de triage interne, correctifs rapides, clause de protection juridique (safe harbor) |
| **Purple team** | Nos outils de détection voient-ils ces techniques d'attaque, et comment les régler ? | Ateliers collaboratifs de quelques jours réunissant attaquants et défenseurs | SOC ou équipe disposant d'un EDR/XDR et d'un SIEM à régler |
| **BAS** (Breach & Attack Simulation) | Nos contrôles fonctionnent-ils encore cette semaine, sans dérive ? | Continu et automatisé, cartographié sur MITRE ATT&CK | SOC capable d'exploiter les écarts (sinon bruit coûteux) |
| **Red team** (et **TLPT** sous DORA) | Un adversaire réaliste peut-il atteindre un objectif métier sans être détecté ni contenu ? | Périodique (1 à 2 ans), confidentiel (non annoncé au SOC), multi-vecteur, 4 à 8 semaines ou plus | Hygiène et résultats de pentests déjà corrigés ; prévenir le SOC fausse la mesure |

## 2. Séquencer selon la maturité

- **Palier 1** : security.txt + VDP dès le lancement ; un pentest applicatif avant l'ouverture au public ou avant un client important.
- **Palier 2** : pentest annuel et après changement majeur (application, API, mobile, cloud) ; bug bounty privé quand le triage est rodé ; premiers ateliers purple team si un SOC/MDR existe.
- **Palier 3** : BAS continu, purple team régulier, red team / TLPT tous les 1 à 3 ans, bug bounty public.

Ne pas sauter d'étape : un red team commandé alors que les pentests ne sont pas corrigés devient du théâtre ; un BAS sans personne pour traiter les écarts produit du bruit.

## 3. Préparer et cadrer un test d'intrusion

À faire avant le test :
- **Périmètre écrit** : URL, API (fournir le contrat OpenAPI/GraphQL), applications mobiles (builds de test), comptes de test **par rôle et par tenant** (au moins deux utilisateurs par rôle pour tester BOLA), environnements, exclusions explicites (production ? tiers ?), créneaux, contacts d'urgence.
- **Autorisation formelle** signée par qui a autorité sur chaque actif ; autorisations des hébergeurs/fournisseurs si leurs conditions l'exigent.
- **Type de test** : boîte grise (comptes fournis + documentation) offre souvent le meilleur rapport coût/couverture ; boîte blanche (accès au code) pour les composants critiques.
- **Méthodologie** de référence attendue : OWASP WSTG (web), OWASP MASTG (mobile), OWASP API Top 10, PTES, et pour les applications IA : injections indirectes, abus d'outils, fuite inter-utilisateurs.
- **Fournir le modèle de menaces** (`methodes/modelisation-menaces.md`) : le testeur vise les scénarios qui comptent.
- Choisir un prestataire qualifié (en France : PASSI qualifié ANSSI pour certains contextes ; certifications CREST, OSCP/OSWE comme indicateurs ; en Allemagne, exigences du BSI selon le contexte).
- Prévenir l'exploitation (sauf red team) pour éviter que le SOC ne bloque l'exercice comme un incident, tout en vérifiant que les alertes se déclenchent.

## 4. Divulgation coordonnée (VDP) et bug bounty

**VDP** (gain immédiat ; sans canal officiel, les chercheurs publient sur des dépôts publics ou les réseaux sociaux) :
- Page de politique : périmètre, actifs exclus, comportements autorisés et interdits (pas de déni de service, pas d'accès aux données d'autres utilisateurs au-delà du strict nécessaire, pas d'ingénierie sociale), délais de réponse, engagement de ne pas poursuivre les chercheurs de bonne foi (safe harbor), politique de publication (ex. 90 jours).
- `/.well-known/security.txt` (RFC 9116) : `Contact`, `Expires` (moins d'un an), `Encryption`, `Policy`, `Preferred-Languages`, `Canonical`, signature OpenPGP recommandée (exemple dans l'axe 7 §7).
- Processus : accusé de réception rapide (quelques jours ouvrés), qualification, correction selon les SLA (`methodes/priorisation-vulnerabilites.md`), crédit au chercheur, avis de sécurité publié (et CVE si produit distribué ; obligation de publication des vulnérabilités corrigées sous le CRA).

**Bug bounty** (programme rémunéré via une plateforme ou en direct) : après un VDP rodé ; démarrer en **privé** avec un périmètre restreint, grille de récompenses par gravité, triage par la plateforme si l'équipe est petite ; prévoir le budget de correction, pas seulement celui des primes.

## 5. Purple team, BAS, red team et TLPT

- **Purple team** : choisir des techniques ATT&CK pertinentes (issues du modèle de menaces et du renseignement), les rejouer une à une avec les défenseurs, mesurer « visible / alerté / bloqué », régler les détections, documenter. Sortie : règles de détection nouvelles ou améliorées (axe 7 §4).
- **BAS** : outils qui rejouent automatiquement des scénarios (exfiltration simulée, mouvement latéral, charges de test inoffensives) pour détecter la dérive des contrôles ; intégrer les écarts au backlog du SOC.
- **Red team** : objectif métier (« accéder aux données de paiement », « publier une mise à jour signée »), règles d'engagement, équipe « blanche » restreinte informée, SOC **non** prévenu, conditions d'arrêt ; restitution conjointe et rejeu en purple team des actions non détectées.
- **TLPT (DORA)** : test fondé sur un renseignement sur la menace spécifique à l'entité, sur les systèmes de production supportant les fonctions critiques, selon le cadre TIBER-EU, au moins tous les 3 ans pour les entités désignées, avec validation par l'autorité (`conformite/dora.md` §4).

## 6. Exploiter les résultats

- Chaque constat devient un ticket avec propriétaire, priorité (grille vraisemblance × impact ou CVSS v4 + contexte) et échéance.
- **Analyse de cause racine** : corriger la classe de faille (ex. une BOLA → patron de dépôt qui impose le contexte + test à deux comptes pour toutes les routes), pas seulement l'instance.
- Ajouter un **test de non-régression** automatisé pour chaque constat.
- **Retest** par le prestataire ou en interne, avec preuve.
- Mettre à jour le modèle de menaces et les détections.
- Suivre des indicateurs : nombre de constats par gravité et par classe d'un test à l'autre, délai de correction.

## 7. Ce que l'agent peut faire lui-même (et ce qu'il ne fait pas)

L'agent qui utilise ce skill **peut**, sur le code et les environnements qu'on lui confie explicitement :
- lancer les outils de test automatisés **de l'équipe** sur ses propres environnements de préprod (ZAP baseline/API scan, Schemathesis, tests à deux comptes, scripts du skill) ;
- écrire des tests de non-régression de sécurité (BOLA, CSRF, validation, signatures) ;
- préparer un cahier des charges de pentest, le périmètre, les comptes de test et le modèle de menaces ;
- rédiger la politique VDP et le fichier security.txt ;
- trier et prioriser les résultats d'un rapport de pentest et proposer les correctifs.

Il **ne** mène **pas** de tests offensifs sur des systèmes dont l'autorisation explicite n'est pas établie dans la demande, ne lance rien contre la production sans accord explicite, et ne produit pas de code d'exploitation : la validation offensive réelle se confie à des testeurs mandatés.
