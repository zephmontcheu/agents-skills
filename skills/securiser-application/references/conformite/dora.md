# Conformité — DORA (règlement (UE) 2022/2554 sur la résilience opérationnelle numérique)

> Rôle de ce fichier : traduire DORA en exigences techniques pour une application d'une entité financière, ou pour un prestataire TIC qui vend à des entités financières. Ce n'est pas un avis juridique. DORA est complété par des normes techniques (RTS/ITS) des autorités européennes de surveillance : s'y référer pour le détail, notamment le RTS sur le cadre de gestion du risque TIC et celui sur la classification et le signalement des incidents.

## Sommaire
1. Qui est concerné ?
2. Cadre de gestion du risque TIC → contrôles techniques
3. Gestion, classification et notification des incidents TIC
4. Tests de résilience opérationnelle numérique (dont TLPT)
5. Risque lié aux prestataires tiers de services TIC
6. Sanctions
7. Preuves que l'agent peut produire
8. Checklist DORA

---

## 1. Qui est concerné ?

- **Entités financières** de l'UE : établissements de crédit, établissements de paiement et de monnaie électronique, entreprises d'investissement, prestataires de services sur crypto-actifs (MiCA), dépositaires centraux, contreparties centrales, plateformes de négociation, gestionnaires de fonds, assurances et réassurances, intermédiaires, institutions de retraite professionnelle, agences de notation, prestataires de services de financement participatif, etc. (régime simplifié pour certaines petites entités).
- **Prestataires tiers de services TIC** : indirectement via les contrats ; les prestataires désignés **critiques** (CTPP) sont directement supervisés au niveau européen.
- **Applicable depuis le 17 janvier 2025.**

## 2. Cadre de gestion du risque TIC → contrôles techniques

| Exigence (articles 5 à 16) | Traduction technique | Axe / fichier |
|---|---|---|
| Gouvernance : l'organe de direction définit, approuve et répond du cadre | Indicateurs, registre des risques, rôles | Axe 7 §11 |
| Identification : inventaire des actifs, fonctions et dépendances, cartographie des flux, évaluation des risques à chaque changement majeur | Inventaire d'actifs et d'API, modèles de menaces, SBOM | Axe 1 §2, `cibles/api.md` §1, `methodes/modelisation-menaces.md` |
| Protection et prévention : sécurité des réseaux, contrôle d'accès strict, authentification forte, chiffrement, gestion des correctifs, gestion des changements | Axes 1 à 6 au palier 2 minimum ; passkeys/MFA, moindre privilège, KMS, priorisation KEV | Axes 1–6 |
| Détection : mécanismes de détection des activités anormales, seuils d'alerte | SIEM/XDR, détections applicatives | Axe 7 §4–§5 |
| Réponse et rétablissement : politique de continuité TIC, plans de réponse et de reprise testés | Playbooks, PRA, RTO/RPO | Axe 7 §8, §10 |
| Politiques de **sauvegarde** et procédures de **restauration** : systèmes de sauvegarde séparés, **tests périodiques de restauration** | 3-2-1-1-0, copie immuable, restaurations chronométrées | Axe 7 §9 |
| Apprentissage et évolution : analyses post-incident, veille | Retours d'expérience, revue des détections | Axe 7 |
| Communication : plans de communication de crise | Canaux hors bande | Axe 7 §8 |

## 3. Gestion, classification et notification des incidents TIC

- Processus de gestion des incidents : détection, journalisation, classification selon les critères du RTS (clients et contreparties affectés, durée, étendue géographique, pertes de données, criticité des services, impact économique).
- **Incident TIC majeur** — délais de notification à l'autorité compétente :

| Rapport | Délai |
|---|---|
| Notification initiale | Dans les 4 h suivant la classification comme majeur, et au plus tard 24 h après la prise de connaissance |
| Rapport intermédiaire | Dans les 72 h suivant la notification initiale (et mises à jour en cas d'évolution significative) |
| Rapport final | Dans le mois suivant le dernier rapport intermédiaire |

- Notification volontaire des **cybermenaces importantes**.
- Information des clients en cas d'impact sur leurs intérêts financiers.
- Implication technique : la classification doit être possible **en quelques heures** → journaux centralisés, inventaire des services et de leur criticité, tableaux de bord d'impact, rôles d'astreinte.

## 4. Tests de résilience opérationnelle numérique (dont TLPT)

- Programme de tests **au moins annuel** des systèmes et applications soutenant des **fonctions critiques ou importantes** : évaluations de vulnérabilités et scans, analyses de logiciels libres, évaluations de la sécurité réseau, analyses d'écarts, revues du code source lorsque c'est possible, tests fondés sur des scénarios, tests de compatibilité, de performance, de bout en bout, **tests d'intrusion**.
- **TLPT** (Threat-Led Penetration Testing, tests d'intrusion fondés sur la menace, cadre TIBER-EU) **au moins tous les 3 ans** pour les entités désignées par les autorités : red team réaliste sur la production, couvrant les fonctions critiques, y compris les prestataires TIC concernés.
- Méthode et séquencement : `methodes/tests-offensifs.md` (le TLPT suppose une hygiène et des pentests déjà corrigés).

## 5. Risque lié aux prestataires tiers de services TIC

- **Registre d'informations** de tous les accords contractuels avec des prestataires TIC (format ITS imposé), transmis aux autorités.
- **Clauses contractuelles obligatoires** (article 30) : description des services, localisation des données et des traitements, disponibilité, intégrité, sécurité, accès et restitution des données, niveaux de service, assistance en cas d'incident, coopération avec les autorités, droits de résiliation, et pour les fonctions critiques : plans d'urgence, participation aux TLPT, **droits d'accès, d'inspection et d'audit**, stratégies de sortie.
- Évaluation du **risque de concentration** et **stratégies de sortie** testées.

Pour un éditeur qui vend à des entités financières : se préparer à fournir ces clauses, des rapports d'audit (ISO 27001, SOC 2), des tests de restauration, une notification d'incident rapide, la localisation des données, et à participer à des tests.

## 6. Sanctions

Sanctions administratives et mesures correctrices fixées par les États membres et prononcées par les autorités de surveillance financière (en Allemagne la BaFin, en France l'ACPR/AMF) ; astreintes possibles pour les prestataires critiques supervisés au niveau européen.

## 7. Preuves que l'agent peut produire

- Inventaire des actifs, fonctions critiques et dépendances (y compris tiers) avec criticité.
- Rapports de tests annuels (scans, pentests, revues de code, restauration).
- Procédure de classification et de notification des incidents avec modèles et preuves d'exercice.
- Politique de sauvegarde et résultats chronométrés des restaurations.
- Contrats et registre d'informations des prestataires TIC.

## 8. Checklist DORA

- [ ] Fonctions critiques ou importantes identifiées et cartographiées (actifs, flux, prestataires)
- [ ] Axes 1 à 7 au palier 2 minimum, palier 3 pour les fonctions critiques
- [ ] Détection d'anomalies et classification d'incident possible en moins de 4 h
- [ ] Notification initiale / intermédiaire / finale préparée (modèles, rôles, astreinte)
- [ ] Sauvegardes séparées et restaurations testées périodiquement
- [ ] Programme de tests annuel ; TLPT tous les 3 ans si désigné
- [ ] Registre d'informations des prestataires TIC et clauses de l'article 30 dans les contrats
- [ ] Stratégies de sortie documentées pour les prestataires critiques
