# Conformité — Cyber Resilience Act (CRA, règlement (UE) 2024/2847)

> Rôle de ce fichier : traduire le CRA en tâches techniques pour une équipe qui fabrique un logiciel ou un produit connecté. Ce n'est pas un avis juridique ; la qualification du produit et la procédure d'évaluation se valident avec un juriste ou l'organisme compétent. Vérifier aussi les actes d'exécution et normes harmonisées publiés depuis.

## Sommaire
1. Le produit est-il concerné ?
2. Calendrier
3. Classification et évaluation de la conformité
4. Exigences essentielles (Annexe I, partie I) → contrôles techniques
5. Gestion des vulnérabilités (Annexe I, partie II) → processus
6. Obligations de signalement (article 14)
7. Documentation, support et marquage
8. Sanctions
9. Preuves que l'agent peut produire
10. Checklist CRA

---

## 1. Le produit est-il concerné ?

Concerné : tout **produit comportant des éléments numériques** mis sur le marché de l'UE dont l'usage prévu implique une connexion de données à un appareil ou un réseau — logiciels livrés (applications desktop et mobiles, logiciels embarqués, bibliothèques commercialisées, firmwares), matériel connecté, et les **solutions de traitement de données à distance** indispensables à une fonction du produit (le backend cloud d'une application ou d'un objet connecté).

Non concerné (en général) : le **SaaS pur** sans produit livré au client (relève plutôt de NIS2), les secteurs couverts par une réglementation propre (dispositifs médicaux, véhicules, aviation, équipements marins), les produits exclusivement militaires ou de sécurité nationale. Le logiciel libre développé **hors activité commerciale** est exclu ; les « intendants du logiciel libre » (fondations qui soutiennent durablement des projets utilisés commercialement) ont un régime allégé.

Acteurs : **fabricant** (obligations principales), importateur, distributeur ; quiconque modifie substantiellement un produit devient fabricant.

## 2. Calendrier

| Date | Étape |
|---|---|
| 10 déc. 2024 | Entrée en vigueur |
| 11 juin 2026 | Dispositions sur les organismes d'évaluation de la conformité |
| **11 sept. 2026** | **Obligations de signalement** (article 14) applicables, y compris aux produits déjà sur le marché |
| **11 déc. 2027** | Application complète : exigences essentielles, SBOM, documentation, évaluation, marquage CE |

## 3. Classification et évaluation de la conformité

| Catégorie | Exemples (Annexes III et IV, à vérifier dans le texte) | Évaluation |
|---|---|---|
| Par défaut (la grande majorité) | Applications, jeux, éditeurs, la plupart des logiciels métier | Auto-évaluation (contrôle interne) |
| Importante — classe I | Systèmes de gestion d'identité et d'accès privilégiés, navigateurs, gestionnaires de mots de passe, logiciels antimalware, VPN, outils de gestion de réseau, SIEM, gestionnaires de démarrage, PKI, systèmes d'exploitation, routeurs, objets domotiques de sécurité… | Norme harmonisée / spécification commune appliquée intégralement, sinon tierce partie |
| Importante — classe II | Hyperviseurs et runtimes de conteneurs, pare-feux, IDS/IPS, microprocesseurs résistants à l'altération… | Évaluation par une tierce partie |
| Critique (Annexe IV) | Boîtiers de sécurité matériels, passerelles de compteurs intelligents, cartes à puce… | Certification européenne de cybersécurité éventuellement exigée |

## 4. Exigences essentielles (Annexe I, partie I) → contrôles techniques

| Exigence (résumé) | Traduction technique | Axe / cible |
|---|---|---|
| Mis sur le marché **sans vulnérabilité exploitable connue** | SCA + SAST + DAST bloquants, priorisation KEV/EPSS, pentest avant release | Axe 4, `methodes/priorisation-vulnerabilites.md` |
| **Sécurisé par défaut**, avec possibilité de réinitialisation | Pas de mot de passe par défaut, services inutiles désactivés, TLS forcé, réglages les plus sûrs par défaut | Axe 2 §2 |
| **Mises à jour de sécurité** (automatiques par défaut, avec possibilité de refus, notification) | Mécanisme de mise à jour signé, anti-rollback, activé par défaut | Axe 2 §8, `cibles/desktop.md` §3, `cibles/mobile.md` §7 |
| Protection contre l'**accès non autorisé** | Authentification forte, gestion des identités et des accès, autorisation par objet | Axe 3 |
| **Confidentialité** des données stockées, transmises, traitées | Chiffrement au repos et en transit, algorithmes à l'état de l'art | Axe 6 |
| **Intégrité** des données, commandes, programmes, configuration | Signatures, MAC, vérification des mises à jour, journal d'altérations | Axes 4, 6 |
| **Minimisation** des données | Collecte limitée, rétention | Axe 6 §1 |
| **Disponibilité** et résilience, y compris contre le déni de service | Limites de ressources, débit, dégradation gracieuse | Axes 1, 5 |
| Limiter l'impact sur d'autres services/réseaux | Egress maîtrisé, pas de capacité de rebond | Axe 1 §7 |
| **Limiter la surface d'attaque**, y compris les interfaces externes | Ports, API et fonctions désactivés par défaut, inventaire | Axes 1, 2 |
| **Réduire l'impact** des incidents (mécanismes d'atténuation d'exploitation) | Durcissement de compilation, sandbox, moindre privilège | Axes 4 §3, 5 |
| **Journaliser et surveiller** l'activité interne pertinente (accès, modification de données/services), avec possibilité de désactivation par l'utilisateur | Journal de sécurité local/distant | Axe 7 §2 |
| **Effacement sûr** et durable des données et réglages, et transfert | Fonction de réinitialisation et d'export | Axe 6 |

## 5. Gestion des vulnérabilités (Annexe I, partie II) → processus

1. **Identifier et documenter les composants**, notamment via un **SBOM** lisible par machine couvrant au minimum les dépendances de premier niveau (formats CycloneDX ou SPDX en versions récentes ; la directive technique allemande BSI TR-03183-2 précise les attentes).
2. **Traiter les vulnérabilités sans délai**, notamment par des mises à jour de sécurité, séparées des évolutions fonctionnelles quand c'est techniquement possible.
3. **Tester et revoir régulièrement** la sécurité du produit.
4. **Publier les informations** sur les vulnérabilités corrigées (description, produits affectés, impact, gravité, remédiation) — avis de sécurité, CSAF, VEX.
5. **Politique de divulgation coordonnée** des vulnérabilités (CVD) et **point de contact** (security.txt, page dédiée).
6. Faciliter le partage d'informations sur les vulnérabilités, y compris des composants tiers (signaler en amont aux mainteneurs).
7. **Distribution sécurisée des mises à jour** (signature, intégrité).
8. Mises à jour de sécurité **gratuites**, diffusées sans délai avec un message d'information aux utilisateurs.

## 6. Obligations de signalement (article 14)

Depuis le **11 septembre 2026**, via la **plateforme unique de signalement de l'ENISA**, au CSIRT coordinateur désigné (et à l'ENISA) :

| Événement | Alerte précoce | Notification | Rapport final |
|---|---|---|---|
| Vulnérabilité **activement exploitée** dans le produit | 24 h après en avoir eu connaissance | 72 h | Au plus tard 14 jours après la disponibilité d'une mesure corrective |
| **Incident grave** affectant la sécurité du produit | 24 h | 72 h | Sous 1 mois |

Également : informer les **utilisateurs** concernés (et le public si nécessaire) de l'incident ou de la vulnérabilité et des mesures d'atténuation. Les micro et petites entreprises ne sont pas sanctionnées pour le non-respect du délai de 24 h de l'alerte précoce ; les intendants du logiciel libre ne sont pas passibles d'amendes.

Implications techniques pour l'agent :
- Procédure écrite : qui détecte, qui qualifie (« activement exploitée » ?), qui notifie, avec modèles prêts.
- Veille : surveiller KEV, CERT, rapports de chercheurs, journaux de détection pour savoir **quand** l'organisation « a connaissance ».
- Capacité à identifier rapidement les versions et clients affectés (SBOM par version, inventaire des déploiements).

## 7. Documentation, support et marquage

- **Évaluation des risques de cybersécurité** documentée et tenue à jour (le modèle de menaces la nourrit directement : `methodes/modelisation-menaces.md`).
- **Documentation technique** (Annexe VII) : description, conception, gestion des vulnérabilités, SBOM (à fournir aux autorités sur demande), résultats de tests, normes appliquées.
- **Période de support** d'au moins **5 ans** (ou la durée d'usage attendue si plus courte), annoncée au moment de l'achat ; mises à jour de sécurité disponibles au moins 10 ans après leur publication.
- **Informations pour l'utilisateur** (Annexe II) : point de contact, usage sûr, fin de support, comment installer les mises à jour, comment déclasser le produit de façon sûre.
- **Déclaration UE de conformité** et **marquage CE** (à partir du 11 décembre 2027).

## 8. Sanctions

- Jusqu'à **15 M€ ou 2,5 %** du chiffre d'affaires annuel mondial (exigences essentielles, obligations des articles 13 et 14).
- Jusqu'à **10 M€ ou 2 %** pour les autres obligations.
- Jusqu'à **5 M€ ou 1 %** pour des informations inexactes ou trompeuses fournies aux autorités.
- Mesures de marché : retrait, rappel, interdiction.

## 9. Preuves que l'agent peut produire

- SBOM par version (fichiers générés en CI, signés) et VEX.
- Rapports des portes de sécurité CI (SARIF archivés par release).
- Modèle de menaces / évaluation des risques datée par version majeure.
- Politique CVD publiée + `security.txt` + historique des avis de sécurité.
- Preuve des réglages sécurisés par défaut (tests automatisés de configuration).
- Procédure de signalement article 14 et preuves d'exercice.
- Documentation de la période de support et du mécanisme de mise à jour.

## 10. Checklist CRA

**Pour septembre 2026 (déjà applicable)**
- [ ] Procédure de signalement 24 h / 72 h / rapport final, rôles désignés, accès à la plateforme ENISA préparé
- [ ] Capacité à savoir quelles versions et quels clients sont affectés par une vulnérabilité (SBOM + inventaire)
- [ ] Canal de réception des vulnérabilités (CVD, security.txt) surveillé

**Pour décembre 2027**
- [ ] Qualification du produit (par défaut / important I / II / critique) et procédure d'évaluation choisie
- [ ] Exigences de l'Annexe I partie I couvertes et testées (tableau §4)
- [ ] SBOM par version, au moins dépendances de premier niveau, format reconnu
- [ ] Mises à jour de sécurité signées, automatiques par défaut, séparées des évolutions fonctionnelles si possible
- [ ] Période de support ≥ 5 ans définie et communiquée
- [ ] Documentation technique, informations utilisateur, déclaration UE de conformité, marquage CE
