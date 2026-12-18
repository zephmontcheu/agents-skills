# Conformité — Directive NIS2 (directive (UE) 2022/2555)

> Rôle de ce fichier : traduire NIS2 en mesures techniques et organisationnelles pour une entité concernée, ou pour un fournisseur dont les clients sont concernés. Ce n'est pas un avis juridique. NIS2 est une **directive** : les obligations précises viennent de la **loi nationale de transposition** (en Allemagne, la loi de mise en œuvre NIS2 modifiant le BSIG, avec enregistrement auprès du BSI ; en France, la loi de transposition et les référentiels de l'ANSSI) — vérifier l'état de la transposition et les textes nationaux en vigueur.

## Sommaire
1. L'entité est-elle concernée ?
2. Gouvernance et responsabilité de la direction (article 20)
3. Les 10 mesures minimales (article 21) → contrôles techniques
4. Signalement des incidents (article 23)
5. Chaîne d'approvisionnement : ce que vos clients NIS2 vont vous demander
6. Supervision et sanctions
7. Preuves que l'agent peut produire
8. Checklist NIS2

---

## 1. L'entité est-elle concernée ?

Critères cumulés (à confirmer selon la loi nationale) :
- **Secteur** listé :
  - haute criticité (Annexe I) : énergie, transports, banques, infrastructures des marchés financiers, santé, eau potable et eaux usées, **infrastructures numériques** (points d'échange Internet, DNS, registres de noms de domaine, **fournisseurs de services d'informatique en nuage**, centres de données, CDN, services de confiance, communications électroniques publiques), **gestion des services TIC en B2B** (fournisseurs de services gérés et de services de sécurité gérés), administration publique, espace ;
  - autres secteurs critiques (Annexe II) : services postaux, gestion des déchets, chimie, alimentation, fabrication (dispositifs médicaux, électronique, machines, véhicules…), **fournisseurs numériques** (places de marché en ligne, moteurs de recherche, plateformes de réseaux sociaux), recherche.
- **Taille** : en général entreprises moyennes et grandes (au moins 50 salariés, ou chiffre d'affaires et bilan annuels supérieurs à 10 M€) ; certains acteurs sont concernés quelle que soit leur taille (DNS, registres, services de confiance, communications électroniques publiques…).
- **Catégorie** : entité **essentielle** (supervision a priori, sanctions plus élevées) ou **importante** (supervision a posteriori).

Un éditeur SaaS qui fournit du cloud ou des services gérés est souvent directement concerné ; un éditeur plus petit l'est indirectement via les exigences de ses clients (§5).

## 2. Gouvernance et responsabilité de la direction (article 20)

- Les **organes de direction approuvent** les mesures de gestion des risques, **supervisent** leur mise en œuvre et peuvent être tenus **responsables** des manquements.
- **Formation obligatoire** des dirigeants (et formation régulière recommandée pour le personnel).
- Conséquences techniques : indicateurs de sécurité présentés à la direction (axe 7 §11), acceptations de risque signées, registre des risques.

## 3. Les 10 mesures minimales (article 21) → contrôles techniques

| Mesure de l'article 21(2) | Traduction technique | Axe / fichier |
|---|---|---|
| a) Analyse des risques et politiques de sécurité des systèmes d'information | Registre des risques, modèles de menaces, politiques courtes | Axe 7 §11, `methodes/modelisation-menaces.md` |
| b) Gestion des incidents | Détection, plan de réponse, playbooks, signalement | Axe 7 §4–§8 |
| c) Continuité des activités : sauvegardes, reprise après sinistre, gestion de crise | 3-2-1-1-0, tests de restauration, RTO/RPO, PRA | Axe 7 §9–§10 |
| d) Sécurité de la chaîne d'approvisionnement (relations avec fournisseurs directs) | Inventaire des fournisseurs, clauses, SBOM, évaluation | Axe 4 §7–§8, axe 7 §11 |
| e) Sécurité de l'acquisition, du développement et de la maintenance, y compris le traitement et la divulgation des vulnérabilités | SSDLC, portes CI, priorisation, CVD | Axe 4, `methodes/priorisation-vulnerabilites.md` |
| f) Politiques et procédures d'évaluation de l'efficacité des mesures | Indicateurs, audits, pentests, BAS | Axe 7, `methodes/tests-offensifs.md` |
| g) Cyber-hygiène de base et formation | CIS IG1, sensibilisation, passkeys | Axes 1–3, `paliers.md` palier 1 |
| h) Cryptographie et, le cas échéant, chiffrement | Politique crypto, TLS, KMS, plan PQC | Axe 6 |
| i) Sécurité des ressources humaines, contrôle d'accès, gestion des actifs | Cycle de vie des accès (SCIM), revues, inventaire des actifs | Axe 3 §11, axe 1 §2 |
| j) Authentification multifacteur ou continue, communications sécurisées (voix, vidéo, texte), communications d'urgence | Passkeys/MFA, messagerie chiffrée, canaux de crise hors bande | Axe 3 §2, axe 7 §8 |

Pour les fournisseurs d'infrastructures et de services numériques (cloud, DNS, centres de données, CDN, services gérés, places de marché, moteurs de recherche, réseaux sociaux…), le **règlement d'exécution (UE) 2024/2690** détaille les exigences techniques et méthodologiques : s'y référer pour le niveau de détail attendu.

## 4. Signalement des incidents (article 23)

Pour tout **incident important** (perturbation grave des services ou pertes financières, ou dommages considérables à des tiers) :

| Étape | Délai |
|---|---|
| Alerte précoce au CSIRT / à l'autorité (indiquer si l'incident semble malveillant ou à effet transfrontière) | 24 h après en avoir eu connaissance |
| Notification d'incident (évaluation initiale, gravité, impact, indicateurs de compromission) | 72 h |
| Rapport intermédiaire | Sur demande |
| Rapport final (description détaillée, cause probable, mesures, impact transfrontière) | 1 mois après la notification |

Informer aussi, sans retard, les **destinataires des services** affectés et, le cas échéant, des mesures qu'ils peuvent prendre. Un même incident peut déclencher RGPD (72 h), CRA (24 h / 72 h) et DORA (4 h) : prévoir un circuit unique de qualification.

## 5. Chaîne d'approvisionnement : ce que vos clients NIS2 vont vous demander

Si l'application est vendue à des entités NIS2, s'attendre à :
- questionnaires de sécurité et preuves (ISO 27001, SOC 2, rapports de pentest) ;
- clauses contractuelles : notification d'incident sous des délais courts, droit d'audit, localisation des données, sous-traitance ultérieure, fin de contrat et réversibilité ;
- SBOM, politique de gestion des vulnérabilités, délais de correction ;
- authentification forte (SSO/SAML/OIDC + MFA) et journaux d'audit disponibles pour le client ;
- continuité (RTO/RPO, sauvegardes).
Préparer ces éléments réduit fortement les cycles de vente.

## 6. Supervision et sanctions

- Entités **essentielles** : supervision a priori (audits, inspections, scans), amende jusqu'à **10 M€ ou 2 %** du chiffre d'affaires annuel mondial.
- Entités **importantes** : supervision a posteriori, amende jusqu'à **7 M€ ou 1,4 %**.
- Mesures possibles contre les dirigeants (interdiction temporaire d'exercer des fonctions de direction pour les entités essentielles, selon la transposition).

## 7. Preuves que l'agent peut produire

- Cartographie des mesures article 21 ↔ contrôles en place (tableau §3 rempli, avec liens vers les configurations et rapports).
- Registre des risques et modèles de menaces datés.
- Rapports de tests (pentest, restauration, exercices de crise).
- Procédure de signalement et journal des incidents.
- Inventaire des fournisseurs et évaluation de leur sécurité.
- Preuves de formation de la direction.

## 8. Checklist NIS2

- [ ] Qualification (secteur, taille, essentielle/importante) confirmée et enregistrement auprès de l'autorité nationale effectué si requis
- [ ] Direction formée, mesures approuvées, indicateurs suivis
- [ ] Les 10 mesures de l'article 21 couvertes et documentées (au minimum palier 1 sur tous les axes, palier 2 sur les systèmes critiques)
- [ ] MFA résistante au phishing pour les accès privilégiés et distants ; communications de crise hors bande
- [ ] Sauvegardes immuables testées, PRA testé
- [ ] Procédure de signalement 24 h / 72 h / 1 mois opérationnelle et exercée
- [ ] Sécurité de la chaîne d'approvisionnement : inventaire, clauses, évaluation des fournisseurs critiques
- [ ] Gestion et divulgation des vulnérabilités (CVD, security.txt)
