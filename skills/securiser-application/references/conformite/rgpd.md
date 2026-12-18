# Conformité — RGPD (règlement (UE) 2016/679) : ce qui se traduit en code

> Rôle de ce fichier : traduire les obligations du RGPD qui pèsent sur la **conception et l'exploitation technique** d'une application. Les bases légales, l'information des personnes, le registre et la relation avec l'autorité relèvent du responsable de traitement et de son DPO ; ce n'est pas un avis juridique. Selon le pays : CNIL (France), BfDI et autorités des Länder (Allemagne).

## Sommaire
1. Quand le RGPD s'applique
2. Protection des données dès la conception et par défaut (article 25)
3. Sécurité du traitement (article 32) → contrôles techniques
4. Droits des personnes : implications techniques
5. Durées de conservation et suppression
6. Sous-traitants, transferts et fournisseurs (dont IA)
7. Analyse d'impact (AIPD, article 35) et LINDDUN
8. Violations de données (articles 33 et 34)
9. Cookies et traceurs
10. Sanctions et responsabilité
11. Preuves que l'agent peut produire
12. Checklist RGPD technique

---

## 1. Quand le RGPD s'applique

Dès que l'application traite des **données personnelles** (toute information se rapportant à une personne identifiée ou identifiable : e-mail, identifiant, IP, identifiant d'appareil, données de localisation, contenu généré, journaux contenant un identifiant…) d'un responsable établi dans l'UE, ou de personnes dans l'UE à qui on offre des biens/services ou dont on suit le comportement. Les **catégories particulières** (article 9 : santé, opinions politiques, religion, orientation sexuelle, biométrie aux fins d'identification, données génétiques…) exigent des garanties renforcées.

## 2. Protection des données dès la conception et par défaut (article 25)

À faire dans le code et l'architecture :
- **Minimisation** : chaque champ collecté a une finalité documentée ; pas de collecte « au cas où » ; formulaires sans champs optionnels sensibles par défaut.
- **Par défaut** : paramètres les plus protecteurs (profil non public, partage désactivé, traceurs non essentiels désactivés).
- **Pseudonymisation** des données dans les traitements secondaires (analytics, entraînement, tests) : identifiants remplacés par des HMAC à clé séparée.
- **Séparation** des données d'identification et des données de contenu quand c'est utile.
- **Cloisonnement** par finalité et par tenant ; accès des équipes internes au moindre privilège et journalisé.
- **Environnements hors production** sans données réelles (données synthétiques ou masquées irréversiblement).

## 3. Sécurité du traitement (article 32) → contrôles techniques

L'article 32 exige des mesures « appropriées » au risque, en citant notamment :

| Mesure citée | Traduction technique | Axe |
|---|---|---|
| Pseudonymisation et chiffrement des données | TLS 1.3, chiffrement au repos, chiffrement champ/enveloppe pour les données sensibles, pseudonymisation | Axe 6 |
| Confidentialité, intégrité, disponibilité et résilience constantes | Contrôle d'accès par objet, authentification forte, intégrité des journaux, anti-DDoS, isolation | Axes 1, 3, 5 |
| Rétablir la disponibilité et l'accès en cas d'incident | Sauvegardes 3-2-1-1-0, PRA testé | Axe 7 §9–§10 |
| Procédure pour **tester, analyser et évaluer régulièrement** l'efficacité des mesures | Portes CI, pentests, revues d'accès, tests de restauration | Axes 4, 7 |

« Approprié » s'évalue selon l'état de l'art, le coût, la nature et le volume des données et le risque : le palier (`paliers.md`) donne un niveau défendable (au moins palier 2 pour des données personnelles de clients à l'échelle d'un service Internet ; palier 3 pour des catégories particulières à grande échelle).

Points d'attention spécifiques :
- **Journaux** : ce sont des traitements de données personnelles (IP, identifiants) ; rétention limitée et justifiée, accès restreint, pas de données sensibles en clair.
- **Accès internes** (support, administrateurs) aux données clients : justifiés, tracés, idéalement avec accès juste-à-temps et consentement du client pour le B2B.

## 4. Droits des personnes : implications techniques

| Droit | Ce que l'application doit savoir faire |
|---|---|
| Accès (article 15) et portabilité (article 20) | Retrouver **toutes** les données d'une personne (bases, stockages, journaux pertinents, index de recherche, RAG, sauvegardes au besoin) et les exporter dans un format structuré (JSON/CSV) ; vérifier l'identité du demandeur |
| Rectification (article 16) | Modifier partout, y compris les copies dénormalisées et les index |
| Effacement (article 17) | Pipeline de suppression qui couvre bases, stockages objet, caches, index de recherche, bases vectorielles, outils tiers (CRM, analytics, support), et une stratégie pour les sauvegardes (expiration naturelle documentée ou **crypto-shredding** via une clé par utilisateur/tenant) |
| Opposition / limitation (articles 18, 21) | Drapeaux de traitement respectés par tous les traitements secondaires |
| Décision automatisée (article 22) | Intervention humaine possible, explication de la logique, notamment pour les systèmes d'IA |

Construire un **inventaire des emplacements de données personnelles** (où, quelle clé de personne, quel propriétaire) : c'est la condition pour répondre dans le délai d'un mois.

## 5. Durées de conservation et suppression

- Une durée par catégorie de données et par finalité, documentée.
- **Purges automatisées** (tâches planifiées, règles de cycle de vie des stockages, TTL sur les index) et testées.
- Comptes inactifs : notification puis suppression ou anonymisation.
- Les journaux et sauvegardes ont leurs propres durées, cohérentes avec la sécurité (les sauvegardes immuables > 30 jours restent justifiées par la résilience ; le documenter).

## 6. Sous-traitants, transferts et fournisseurs (dont IA)

- **Contrat de sous-traitance** (article 28) avec chaque fournisseur qui traite des données pour vous (hébergeur, e-mail, analytics, support, **fournisseur de modèles d'IA**), liste des sous-traitants ultérieurs.
- **Transferts hors UE** : décision d'adéquation (dont le cadre UE–États-Unis pour les entreprises certifiées), ou clauses contractuelles types avec analyse d'impact du transfert ; préférer des régions UE chez les fournisseurs cloud et IA.
- Fournisseurs d'IA : pas d'entraînement sur vos données, rétention définie, localisation ; minimisation et masquage avant envoi (`cibles/ia.md` §10).
- SDK tiers dans les applications mobiles et web : ce sont souvent des destinataires de données — inventaire et base légale.

## 7. Analyse d'impact (AIPD, article 35) et LINDDUN

Une AIPD est requise pour les traitements susceptibles d'engendrer un risque élevé (profilage à grande échelle, catégories particulières à grande échelle, surveillance systématique, nouvelles technologies comme certains usages de l'IA, croisement de jeux de données…). Les listes nationales des autorités précisent les cas.

L'agent peut préparer la partie technique : description des flux (DFD), mesures de sécurité en place, et une **analyse LINDDUN** (Linking, Identifying, Non-repudiation, Detecting, Data disclosure, Unawareness, Non-compliance) qui identifie les risques pour la vie privée que STRIDE ignore — méthode dans `methodes/modelisation-menaces.md`.

## 8. Violations de données (articles 33 et 34)

- **Notification à l'autorité de contrôle** dans les **72 heures** après en avoir pris connaissance, sauf si la violation n'est pas susceptible d'engendrer un risque pour les personnes ; justification si notification tardive ; notification possible en plusieurs fois.
- **Communication aux personnes** concernées sans délai indu si risque **élevé** (sauf si les données étaient chiffrées de façon à les rendre inintelligibles, avec clés non compromises — un argument fort pour le chiffrement de l'axe 6).
- **Registre interne** de toutes les violations, même non notifiées.
- Implications techniques : journaux permettant de déterminer **quelles données de quelles personnes** ont été exposées (sinon il faut supposer le pire), procédure de qualification intégrée au plan de réponse (axe 7 §8), articulation avec NIS2/CRA/DORA.

## 9. Cookies et traceurs

Relève de la directive ePrivacy et de sa transposition (en France, lignes directrices de la CNIL ; en Allemagne, TDDDG) : **consentement préalable** pour tout traceur non strictement nécessaire (analytics non exemptés, publicité, réseaux sociaux), refus aussi simple que l'acceptation, pas de dépôt avant consentement, preuve du consentement, retrait possible. Techniquement : chargement conditionnel des scripts tiers (ce qui rejoint l'inventaire des scripts, axe 2 §6).

## 10. Sanctions et responsabilité

- Jusqu'à **20 M€ ou 4 %** du chiffre d'affaires annuel mondial pour les violations des principes, des bases légales, des droits et des transferts ; jusqu'à **10 M€ ou 2 %** pour d'autres obligations (dont les articles 25 à 39 : sécurité, AIPD, notification…).
- **Responsabilité civile** (article 82) : réparation du dommage matériel ou moral subi par les personnes.
- **Responsabilité de démontrer** la conformité (article 5(2)) : d'où l'importance des preuves.

## 11. Preuves que l'agent peut produire

- Inventaire des données personnelles par emplacement (schéma, champs, finalité, durée).
- Description technique des mesures article 32 (chiffrement, accès, sauvegardes, tests) avec références aux configurations.
- Analyse LINDDUN et contribution technique à l'AIPD.
- Tests automatisés des pipelines d'export et d'effacement.
- Procédure de violation de données et registre.

## 12. Checklist RGPD technique

- [ ] Inventaire des données personnelles et de leurs emplacements (y compris journaux, caches, index, RAG, outils tiers)
- [ ] Minimisation et réglages protecteurs par défaut
- [ ] Chiffrement en transit et au repos ; chiffrement champ/enveloppe pour les données sensibles ; pseudonymisation des traitements secondaires
- [ ] Contrôle d'accès par objet, accès internes tracés et justifiés
- [ ] Export et effacement automatisés, testés, couvrant les systèmes tiers et la stratégie de sauvegarde
- [ ] Durées de conservation appliquées par des purges automatiques
- [ ] Contrats de sous-traitance et analyse des transferts pour chaque fournisseur (dont IA)
- [ ] AIPD / LINDDUN pour les traitements à risque élevé
- [ ] Procédure de violation 72 h et registre ; journaux suffisants pour qualifier l'étendue
- [ ] Consentement avant traceurs non essentiels
