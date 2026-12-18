# Axe 7 — Détection, résilience et gouvernance

> Objectif : quand une barrière cède (et une finira par céder), le voir vite, le prouver, contenir, restaurer, notifier dans les délais — et piloter l'ensemble des six autres axes dans la durée pour qu'ils ne se dégradent pas en silence.
> Actifs concernés : l'organisation entière, les produits et services exploités.
> Risques couverts : intrusion non détectée, journaux effacés ou falsifiés, rançongiciel sur les sauvegardes, correctifs trop lents, fatigue d'alerte, notification réglementaire manquée, sécurité « déclarative » qui dérive entre deux audits.
> Correspondances : OWASP A09 (journalisation et **alerte**) · ASVS 5.0 V16 · NIST CSF 2.0 (Govern, Detect, Respond, Recover) · CIS Controls 7, 8, 11, 17, 18 · ISO/IEC 27001 A.5.24–A.5.30, A.8.15–A.8.16 · NIST SP 800-61 (réponse à incident), SP 800-86 et ISO/IEC 27043 (préparation forensique).

## Sommaire
1. Principes
2. Journalisation applicative : quoi, comment, sans fuite
3. Journaux inviolables : tamper-resistant, WORM, tamper-evident
4. Détection : SIEM, XDR, SOAR et ingénierie de détection
5. Maîtriser la fatigue d'alerte
6. Gestion des vulnérabilités (résumé)
7. Validation offensive (résumé) et divulgation coordonnée
8. Réponse à incident et notifications réglementaires
9. Sauvegardes immuables : règle 3-2-1-1-0
10. Continuité et reprise d'activité
11. Gouvernance du programme de sécurité
12. Facteurs humains et modes d'échec courants
13. Vérification
14. Pièges fréquents
15. Checklist par palier

---

## 1. Principes

- **Journaliser sans alerter ne sert à rien** (l'OWASP a renommé A09 « Logging and **Alerting** Failures »). Chaque événement journalisé important a une règle, un seuil, un destinataire et un playbook.
- **La preuve doit survivre à l'attaquant** : un administrateur root compromis ne doit pas pouvoir effacer ses traces sans que cela se voie.
- **La restauration est le dernier rempart** : si les sauvegardes tombent avec la production, tout le reste n'a servi à rien.
- **Conformité ≠ sécurité** : un contrôle vérifié une fois par an se dégrade silencieusement. Vérification continue, automatisée, et validée par des tests offensifs.
- **Progressivité** : un petit SOC qui traite toutes ses alertes vaut mieux qu'un grand SIEM que personne ne lit.

## 2. Journalisation applicative : quoi, comment, sans fuite

**Événements à journaliser** (au minimum) :
- Authentification : succès, échecs, verrouillages, MFA (ajout/suppression de facteur), récupération de compte, changement de mot de passe/e-mail.
- Sessions et jetons : création, révocation, réutilisation détectée d'un refresh token.
- **Autorisation refusée** (403/404 sur ressource existante d'un autre tenant) : signal majeur de BOLA en cours.
- Actions d'administration et changements de privilèges, de configuration, de politiques.
- Accès aux données sensibles en masse (exports, téléchargements), usage des clés KMS.
- Validation d'entrée rejetée à fort volume, erreurs serveur, déclenchements WAF/limitation de débit.
- Événements de cycle de vie : déploiement, version, démarrage/arrêt.

**Format** : JSON structuré, horodatage UTC ISO 8601 avec millisecondes (horloges synchronisées NTP/chrony), niveau, identifiant de corrélation (trace OpenTelemetry), identité de l'acteur (utilisateur, workload, agent IA), tenant, action, ressource, résultat, IP source vue par un proxy de confiance, user-agent.

```json
{"ts":"2026-12-18T08:12:44.312Z","niveau":"WARN","evenement":"authz.refus",
 "acteur":{"type":"user","id":"u_8f2"},"tenant":"t_17","action":"facture.lire",
 "ressource":"facture/9c1e","resultat":"refus","raison":"hors_perimetre",
 "ip":"203.0.113.7","trace_id":"4bf92f3577b34da6a3ce929d0e0e4736"}
```

**Ne jamais journaliser** : mots de passe, jetons, cookies, clés, en-têtes `Authorization`, numéros de carte, données de santé en clair ; masquer ou pseudonymiser les données personnelles. Neutraliser les retours à la ligne et caractères de contrôle (injection de journaux).

**Acheminement** : vers un collecteur centralisé hors de la machine (l'attaquant qui prend le serveur ne doit pas atteindre l'historique), avec tampon local en cas de coupure et alerte si une source se tait.

**Rétention** : selon les obligations (souvent 12 mois consultables, davantage archivés) et la durée médiane de présence des attaquants.

## 3. Journaux inviolables : tamper-resistant, WORM, tamper-evident

Trois niveaux de garantie à ne pas confondre (préparation forensique, ISO/IEC 27043, NIST SP 800-86) :

| Niveau | Mécanisme | Limite |
|---|---|---|
| Résistant à l'altération (tamper-resistant) | Permissions, journaux en ajout seul (`chattr +a`) | L'utilisateur root peut contourner |
| Inaltérable (tamper-proof / WORM) | Stockage en écriture unique : S3 Object Lock mode **Compliance**, Azure Immutable Blob, GCS Bucket Lock | Repose sur la confiance envers l'opérateur de stockage |
| À altération décelable (tamper-evident) | Chaînage cryptographique (hash SHA-256 de chaque entrée incluant le précédent, ou arbre de Merkle), racine ancrée hors machine (collecteur distant, WORM séparé, horodatage RFC 3161) | Détecte, n'empêche pas |

**Position la plus défendable** en audit ou en enquête : journal tamper-evident exporté en temps réel vers un stockage WORM séparé (autre compte cloud, autres administrateurs).

Principe du chaînage (illustration) :

```python
import hashlib, json
def sceller(entree: dict, hash_precedent: str) -> dict:
    corps = json.dumps(entree, sort_keys=True, separators=(",", ":"))
    h = hashlib.sha256((hash_precedent + corps).encode()).hexdigest()
    return {**entree, "prev": hash_precedent, "hash": h}
# Toutes les N minutes : publier le dernier hash (ou la racine Merkle) dans un stockage WORM distinct
# et/ou le faire horodater par une autorité RFC 3161. Vérification = recalculer la chaîne.
```

Pour les journaux d'audit cloud : activer la validation d'intégrité native (CloudTrail log file validation), copier vers un compte « journaux » isolé avec Object Lock.

## 4. Détection : SIEM, XDR, SOAR et ingénierie de détection

Rôles :
- **SIEM** : collecte large (applications, cloud, identité, réseau), pistes d'audit réglementaires, rétention longue, corrélation.
- **XDR / EDR** : corrélation native terminaux, identité, e-mail, cloud ; moins de bruit ; réponse sur l'endpoint.
- **SOAR** : automatisation des réponses standard (enrichissement, isolement d'un hôte, révocation de session, blocage d'IP) avec approbation humaine pour les actions lourdes.
- **IDS/IPS / NDR** : visibilité réseau (Suricata, Zeek) là où les endpoints ne sont pas instrumentables.

Ingénierie de détection :
- Règles **versionnées comme du code** (format Sigma convertible vers chaque SIEM), testées, revues, avec propriétaire.
- Cartographiées sur **MITRE ATT&CK** pour mesurer la couverture.
- Chaque règle a : hypothèse, sources, seuil, faux positifs connus, gravité, playbook associé.

Détections prioritaires pour une application :
| Détection | Signal |
|---|---|
| Credential stuffing | Pic d'échecs de connexion distribués sur beaucoup de comptes |
| Prise de compte | Connexion réussie depuis nouvel appareil/ASN puis changement d'e-mail/MFA |
| BOLA / énumération | Rafale de refus d'autorisation ou de 404 sur des identifiants séquentiels par un même acteur |
| Vol de jeton | Même session/refresh token utilisé depuis deux contextes incompatibles ; réutilisation de refresh token |
| Exfiltration | Volume d'export ou de `Decrypt` KMS anormal pour un acteur |
| Élévation de privilèges | Attribution de rôle admin, création de clé d'API admin, désactivation de MFA |
| Compromission de workload | Alertes eBPF (shell dans conteneur, connexion sortante inconnue), axe 5 |
| Chaîne logicielle | Publication d'artefact hors pipeline, image non signée tentée à l'admission |
| Désactivation de défenses | Arrêt d'un agent, suppression de journaux, modification de rétention, désactivation d'une règle |
| Sauvegardes | Tentative de suppression ou de raccourcissement de rétention (alerte 24/7) |

## 5. Maîtriser la fatigue d'alerte

Les SOC reçoivent des milliers d'alertes par jour, dont une large part reste non investiguée ; les taux de faux positifs déclarés sont très élevés (les chiffres publiés varient beaucoup et reposent souvent sur des estimations). Cause mathématique : **le paradoxe du taux de base** — une règle avec seulement 0,1 % de fausses alarmes sur 1 000 000 d'événements bénins par jour produit 1 000 fausses alertes pour quelques attaques réelles.

À faire :
- Peu de règles, très spécifiques, plutôt que beaucoup de règles larges ; mesurer pour chaque règle le taux de vrais positifs et la supprimer ou l'affiner si elle ne sert pas.
- Agréger les alertes en **incidents** corrélés (même acteur, même ressource, même fenêtre).
- Enrichissement automatique (identité, criticité de l'actif, réputation, historique) avant présentation à l'analyste.
- Triage assisté par IA possible (regroupement, résumé, priorisation), mais **la décision de confinement reste humaine** et les règles de suppression automatique sont revues par des humains.
- Revue trimestrielle des alertes ignorées et des suppressions.
- Mesurer : délai de détection (MTTD), délai de réponse (MTTR), part d'alertes traitées, taux de vrais positifs.

## 6. Gestion des vulnérabilités (résumé)

Le score CVSS seul n'est pas un indicateur de risque. Ordre de triage :
1. **KEV** (exploitation confirmée) sur un composant exposé ou atteignable → urgence absolue.
2. Puis **EPSS** croisé avec l'exposition Internet et l'**atteignabilité** (chemin réel vers la fonction vulnérable), éventuellement arbre **SSVC**.
3. **CVSS v4.0** pour départager, sans écarter les failles réseau non authentifiées de score moyen.

SLA indicatifs (à adapter) : KEV exposé 48–72 h (plus vite si exploitation active ciblée) ; critique atteignable 7 jours ; haute 30 jours ; reste au fil des mises à jour. Méthode détaillée : `methodes/priorisation-vulnerabilites.md`.

## 7. Validation offensive (résumé) et divulgation coordonnée

Les scanners ne trouvent pas les failles de logique métier ni les enchaînements créatifs. Séquence selon la maturité : pentest → VDP/bug bounty → purple team → BAS continu → red team (TLPT sous DORA). Méthode détaillée : `methodes/tests-offensifs.md`.

**Gain immédiat** : publier une politique de divulgation coordonnée et un fichier `/.well-known/security.txt` (RFC 9116) :

```
Contact: mailto:security@exemple.fr
Expires: 2027-11-30T23:00:00.000Z
Encryption: https://exemple.fr/.well-known/pgp-key.txt
Policy: https://exemple.fr/securite/divulgation
Preferred-Languages: fr, en
Canonical: https://exemple.fr/.well-known/security.txt
```

`Expires` à moins d'un an (le renouveler), fichier idéalement signé OpenPGP, boîte surveillée avec accusé de réception sous quelques jours, clause de protection juridique (« safe harbor ») pour les chercheurs de bonne foi.

## 8. Réponse à incident et notifications réglementaires

À faire :
- **Plan de réponse** écrit (NIST SP 800-61) : rôles (responsable d'incident, technique, communication, juridique, dirigeant), canaux de crise hors du SI potentiellement compromis, contacts externes (assureur, prestataire de réponse à incident, CERT, autorités).
- **Playbooks** testés pour : compromission de compte, fuite de secret (révoquer, faire tourner, rechercher l'usage), rançongiciel, fuite de données personnelles, compromission de la chaîne logicielle (dépendance ou pipeline), compromission d'un agent IA, DDoS.
- **Préparation forensique** : journaux centralisés et inviolables, horloges synchronisées, capacité de capture mémoire/disque, procédure de conservation des preuves (chaîne de custody), images des conteneurs conservées.
- **Exercices sur table** (tabletop) au moins annuels avec la direction.
- **Délais de notification** à intégrer au plan (voir `conformite/`) :

| Cadre | Délais |
|---|---|
| RGPD | Autorité de contrôle sous 72 h après prise de connaissance d'une violation à risque ; personnes concernées sans délai si risque élevé |
| NIS2 | Alerte précoce 24 h, notification 72 h, rapport final sous 1 mois |
| CRA (depuis le 11 sept. 2026) | Vulnérabilité activement exploitée ou incident grave : alerte 24 h, notification 72 h, rapport final 14 jours (vulnérabilité, après correctif) / 1 mois (incident), via la plateforme unique de l'ENISA |
| DORA | Incident TIC majeur : notification initiale sous 4 h après classification (et au plus tard 24 h après détection), intermédiaire 72 h, finale 1 mois |
| PCI DSS | Selon le contrat avec les réseaux de cartes et l'acquéreur (immédiat) |

## 9. Sauvegardes immuables : règle 3-2-1-1-0

Les attaquants ciblent les sauvegardes dans la grande majorité des attaques par rançongiciel ; les victimes dont les sauvegardes sont compromises paient plus souvent, plus cher, et reprennent beaucoup plus lentement.

Règle **3-2-1-1-0** :
- **3** copies (production + 2 sauvegardes indépendantes) ;
- **2** types de supports distincts ;
- **1** copie hors site, géographiquement isolée ;
- **+1** copie **immuable ou hors ligne** : S3 Object Lock en mode **Compliance** (même root ne peut supprimer ni raccourcir la rétention), dépôt Linux durci (SSH désactivé, pas de sudo, hors du domaine Active Directory de production), bandes externalisées ;
- **0** erreur à la restauration vérifiée : tests complets **chronométrés** par rapport au RTO, recherche de persistance malveillante dans les données restaurées.

À faire aussi :
- Rétention immuable **> 30 jours** (les intrus restent souvent présents des semaines avant de chiffrer).
- Console de sauvegarde avec identifiants **dédiés hors domaine**, MFA forte, comptes séparés ; clés de chiffrement des sauvegardes stockées séparément.
- **Alertes 24/7** sur toute tentative de suppression, de modification de rétention ou de désactivation de tâche — la plupart des rançongiciels sont déclenchés hors heures ouvrées.
- **Ordre de reprise** documenté : identité (annuaire, IdP, DNS) → réseau et secrets/KMS → bases de données → applications.
- Sauvegarder aussi : configuration IaC, secrets (coffre), configuration IdP, règles de détection, dépôts de code et registres d'artefacts.

## 10. Continuité et reprise d'activité

À faire :
- Définir **RTO** (durée d'interruption acceptable) et **RPO** (perte de données acceptable) par service, avec le métier.
- Architecture alignée : multi-zones par défaut, multi-régions pour les RTO courts, infrastructure reconstructible par IaC.
- **Plan de reprise** testé (au moins annuel ; trimestriel pour les services critiques), y compris le scénario « compte cloud principal compromis » (comptes de secours, accès « bris de glace »).
- Chaos engineering et injection de fautes en préprod (axe 2 §3) pour vérifier l'échec fermé et la résilience.

## 11. Gouvernance du programme de sécurité

À faire :
- **Responsabilités** : un responsable sécurité désigné ; un propriétaire par application ; des « security champions » dans les équipes produit ; la direction responsable (NIS2 l'impose et exige sa formation).
- **Cadres** : NIST CSF 2.0 pour le pilotage du risque (fonction **Govern**), CIS Controls v8.1 pour l'exécution technique priorisée (IG1 → IG3), ISO/IEC 27001:2022 pour la certification du SMSI, SOC 2 Type II pour les clients américains ; OWASP SAMM pour mesurer la maturité du cycle logiciel (5 fonctions, 15 pratiques, niveaux 0 à 3). Détails : `conformite/cadres-volontaires.md`, `referentiels.md`.
- **Registre des risques** vivant, relié au modèle de menaces et aux écarts d'audit, avec acceptations de risque signées et datées.
- **Politiques courtes et applicables** : développement sécurisé, gestion des accès, cryptographie, journalisation, réponse à incident, usage de l'IA générative (outils approuvés, données interdites, revue du code généré).
- **Risque tiers** : inventaire des fournisseurs et sous-traitants, exigences contractuelles (notification d'incident, SBOM, crypto-agilité, droit d'audit), revue proportionnée au risque — les compromissions via des tiers ont fortement augmenté.
- **Shadow AI** : DLP sur les usages d'IA, catalogue d'outils approuvés, sensibilisation.
- **Indicateurs** : couverture des portes CI, délais de correction par classe (KEV, critique), part des services au palier visé, MTTD/MTTR, résultats de restauration, couverture MFA résistante au phishing, âge des secrets.

## 12. Facteurs humains et modes d'échec courants

Modes d'échec les plus fréquents, quelle que soit la taille de l'organisation :
- **Erreurs de configuration** (stockage public, règle réseau ouverte, debug actif) : antidote = IaC + scans + CSPM + revues, pas de modifications manuelles.
- **Fatigue d'alerte** (§5).
- **Ingénierie sociale** : phishing (de plus en plus sur mobile, SMS et messageries), appels au support pour réinitialiser un compte, faux fournisseurs. Antidote technique prioritaire = passkeys + procédures de vérification du support ; la sensibilisation aide mais ne suffit pas.
- **Correctifs lents** : il faut souvent des mois pour corriger la moitié des faiblesses de permissions et mots de passe faibles ; d'où la priorisation et l'automatisation.

Compromis coût / efficacité / expérience utilisateur selon la taille :
| Organisation | Priorités raisonnables | À éviter |
|---|---|---|
| Startup / petite équipe | IdP managé + passkeys, services managés, CDN/WAF managé, portes CI de base, sauvegardes immuables, security.txt | Construire un SOC, outils lourds non exploités |
| PME / scale-up | ASVS L2, modélisation des menaces, WAAP, Kubernetes restreint, XDR managé (MDR), pentest annuel | Accumuler des outils sans propriétaire |
| Grande organisation / secteur critique | Palier 3, SOC 24/7, red team/TLPT, ReBAC, PQC, confidential computing | Conformité purement déclarative, silos entre équipes |

Côté utilisateurs : chaque friction (challenge anti-bot, step-up MFA, déconnexion) doit être proportionnée au risque de l'action ; les passkeys améliorent à la fois sécurité et taux de réussite de connexion.

## 13. Vérification

| Contrôle | Comment vérifier |
|---|---|
| Alertes branchées | Simuler 20 échecs de connexion, une attribution de rôle admin, un shell dans un conteneur → alertes reçues et tracées jusqu'au playbook |
| Journaux propres | Recherche de jetons/mots de passe/numéros de carte dans les journaux centralisés → zéro |
| Intégrité des journaux | Vérification de la chaîne de hachage / validation CloudTrail ; Object Lock en mode Compliance sur le compartiment de journaux |
| Sauvegardes | Restauration complète chronométrée sur environnement isolé, comparaison au RTO ; tentative de suppression d'une sauvegarde immuable → refusée et alertée |
| Notification | Exercice sur table : la décision de notifier (RGPD/NIS2/CRA/DORA) est prise et documentée dans les délais |
| security.txt | `curl https://exemple.fr/.well-known/security.txt` : champs `Contact` et `Expires` valides (non expiré) |
| Vulnérabilités | Aucune KEV ouverte sur un composant exposé au-delà du SLA |

## 14. Pièges fréquents

- Journaux complets mais sur la même machine que l'application (effacés avec elle).
- Sauvegardes accessibles avec les identifiants du domaine de production.
- Jamais de test de restauration complète « parce que les jobs sont verts ».
- Red team commandée avant d'avoir corrigé les résultats des pentests (exercice de théâtre).
- BAS déployé sans SOC capable d'exploiter les écarts (bruit coûteux).
- Prévenir le SOC d'un exercice red team (fausse la mesure).
- Suppression automatique d'alertes par l'IA sans revue humaine.
- Politique de sécurité de 80 pages que personne n'applique.

## 15. Checklist par palier

**Palier 1 — socle**
- [ ] Journalisation structurée des événements d'authentification, d'autorisation et d'administration, centralisée hors machine
- [ ] Alertes sur les cas critiques (credential stuffing, admin, suppression de sauvegarde) avec destinataire
- [ ] Sauvegardes 3-2-1-1-0 avec copie WORM isolée du domaine de production ; un test de restauration documenté
- [ ] Priorisation KEV puis EPSS avec SLA écrits
- [ ] `/.well-known/security.txt` et politique de divulgation
- [ ] Plan de réponse à incident minimal avec délais de notification applicables

**Palier 2 — industrialisation**
- [ ] Journaux tamper-evident consolidés dans un SIEM/XDR ; rétention conforme
- [ ] Détections versionnées (Sigma) mappées ATT&CK, revue des faux positifs
- [ ] Pentest annuel et après changement majeur
- [ ] Procédure de notification CRA 24 h / 72 h (et NIS2/RGPD/DORA selon le cas) opérationnelle
- [ ] Exercices sur table annuels, playbooks testés, RTO/RPO définis et testés
- [ ] Gouvernance : responsables, champions, registre des risques, évaluation SAMM

**Palier 3 — haute criticité**
- [ ] SOC 24/7 (interne ou MDR) avec triage assisté par IA sous supervision humaine
- [ ] Cycle continu BAS + purple team + red team / TLPT
- [ ] Préparation forensique complète (captures, chaîne de preuves) ; journaux ancrés RFC 3161
- [ ] Reprise testée sur scénario de compromission du compte cloud principal
- [ ] Indicateurs de sécurité suivis par la direction

Voir aussi : `methodes/priorisation-vulnerabilites.md`, `methodes/tests-offensifs.md`, `conformite/*`, `paliers.md`, axe 5 (détection eBPF), axe 6 (chiffrement des sauvegardes).
