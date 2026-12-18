# Profils d'organisation (`--profil startup|scaleup|regule`)

> Tenter de déployer tout l'arsenal d'un coup paralyse une équipe. Le profil dit ce qui est attendu **maintenant** ; le reste est marqué « trajectoire ». La logique est proportionnée, dans l'esprit d'OWASP SAMM et ASVS.

## Sommaire
1. Déduire le profil
2. Matrice par phase
3. Seuils et cadences par profil
4. Passer au profil suivant

---

## 1. Déduire le profil

| Indice dans le dépôt ou la demande | Profil |
|---|---|
| Un ou deux dépôts, un monolithe ou une SPA + API, une petite équipe, produit en recherche de marché | `startup` |
| Plusieurs services, Kubernetes, plusieurs équipes, fonctionnalités IA en production, trafic significatif | `scaleup` |
| Finance (DORA), santé (IEC 62304), paiement par carte (PCI DSS), produit livré chez l'utilisateur dans l'UE (CRA), embarqué critique (DO-178C, ISO 26262), secteur public (RGAA) | `regule` |

En cas de doute, retenir le profil inférieur et signaler les éléments du profil supérieur qui s'appliquent déjà (exemple : une startup qui encaisse des cartes a des exigences PCI DSS). Annoncer le profil et la raison en une ligne. Un projet personnel ou étudiant se traite comme `startup` allégé : socle seulement.

## 2. Matrice par phase

| Phase | Startup / équipe agile (5–20 pers.) | Scale-up cloud / microservices / IA (20–150 pers.) | Entreprise régulée (finance, santé, CRA, embarqué) |
|---|---|---|---|
| **Avant production** | Typage strict + linter + SonarQube Clean as You Code ; Testing Trophy (Vitest/pytest/JUnit + Testcontainers + 5 à 10 parcours E2E Playwright) ; SAST, SCA et secrets bloquants ; axe-core en CI ; données 100 % synthétiques | + contrats Pact / BDCT (OpenAPI, AsyncAPI) ; charge k6 en CI ; mutation testing sur le domaine cœur ; ASVS L2 + priorisation KEV/EPSS/joignabilité ; SBOM CycloneDX + SLSA L2 ; DeepEval/RAGAS + red teaming Promptfoo pour les fonctionnalités IA | + ASVS L2/L3, MASVS L2+R+P pour le mobile ; SLSA Build L3 + Source L3/L4 ; vérification formelle (TLA+/Kani) ou DO-178C/ISO 26262 (SIL/PIL/HIL + MC/DC) ; audit d'accessibilité complet (RGAA / EN 301 549) ; données anonymisées et subsetting auditable ; inventaire CBOM et trajectoire post-quantique |
| **Pendant le déploiement** | Rolling update ou Blue/Green managé ; Expand & Contract discipliné ; smoke test post-déploiement sur le parcours de revenu | Canary automatisé (Argo Rollouts ou Flagger + Prometheus) ; feature flags et dark launching ; pgroll ou linters SQL en CI ; Test Impact Analysis et sharding ; Kyverno avec Pod Security « restricted » | Progressive delivery multi-régions avec shadow testing sur les réécritures critiques ; séparation des pouvoirs et preuves traçables ; signature HSM, notarisation, Artifact Signing des clients livrés |
| **Après la mise en production** | Traces et métriques OpenTelemetry + alertes SLO/budget d'erreur ; synthetic monitoring des flux critiques ; renouvellement TLS automatisé (ACME) ; security.txt ; sauvegardes 3-2-1-1-0 restaurées chaque trimestre | Profilage continu eBPF (Pyroscope/Parca) ; RUM ; A/B testing avec SRM et CUPED ; chaos engineering ciblé (Chaos Mesh/Litmus) ; WAAP + détection eBPF (Falco) ; pentest annuel et par release majeure | Blocage eBPF dans le noyau (Tetragon) + journaux inviolables ; SOC/XDR à faux positifs < 10 % ; Game Days DR/ransomware complets ; red team / TLPT DORA, purple team, BAS continu ; processus de notification CRA (24 h / 72 h) et NIS2 |

## 3. Seuils et cadences par profil

| Élément | Startup | Scale-up | Régulé |
|---|---|---|---|
| Couverture de branches sur le nouveau code | ≥ 80 % (porte Sonar) | ≥ 80 % | ≥ 80 % + MC/DC si critique |
| Score de mutation | — (ponctuel sur le cœur) | > 70 % sur le domaine cœur, sur les diffs | > 70 % sur tout le code critique |
| Parcours E2E | 5 à 10 | par équipe, parcours critiques uniquement | + matrice de compatibilité contractuelle |
| Performance | smoke k6 sur PR | + charge au merge, soak/stress la nuit | + campagnes de capacité documentées |
| Tests instables tolérés en porte bloquante | 0 | 0 | 0 |
| Temps CI de PR visé | < 10 min | < 10–15 min (sharding, TIA) | selon contraintes, preuves archivées |
| Restauration de sauvegarde | trimestrielle | mensuelle automatisée | mensuelle + exercices DR complets |
| Pentest | avant lancement public | annuel + release majeure | annuel + release majeure + exigences sectorielles (PCI DSS 11.4, TLPT DORA) |

## 4. Passer au profil suivant

Signes qu'il faut passer de `startup` à `scaleup` : plus de 3 services déployés séparément, plusieurs équipes qui se cassent mutuellement des intégrations, CI de PR > 15 min, incidents liés au déploiement, fonctionnalités IA en production.
Signes du passage à `regule` : premier client soumis à DORA, NIS2 ou PCI DSS ; produit livré chez l'utilisateur dans l'UE (CRA) ; données de santé ; certification exigée (ISO 27001, SOC 2).
