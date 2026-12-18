# Métriques de pilotage et lutte contre les tests instables

> Utilisé surtout en mode `diagnostic` et `plan`. Piloter la qualité au seul taux de couverture ou au nombre de tests produit des métriques cosmétiques et des suites rigides. Ce fichier donne les indicateurs qui comptent et le protocole pour contenir les tests instables (flaky) sans les masquer.

## Sommaire
1. Les 5 métriques DORA
2. Taux d'échappement des défauts (DER) et efficacité de suppression (DRE)
3. Couverture, score de mutation, ROI de l'automatisation
4. Tests instables : la loi combinatoire et le protocole en trois étapes
5. Optimiser le temps de CI (renvoi)

---

## 1. Les 5 métriques DORA

| Métrique | Ce qu'elle mesure |
|---|---|
| Fréquence de déploiement | À quelle fréquence on livre en production |
| Lead time des changements | Du commit à la production |
| Change Fail Rate | Part des déploiements qui provoquent une panne |
| Temps de restauration (Failed deployment recovery time) | Délai pour rétablir après un déploiement en échec |
| **Deployment Rework Rate** (5e métrique, ajoutée en 2024–2025) | Part des déploiements non planifiés provoqués par un incident en production |

- Le rapport DORA 2025 remplace les quatre paliers (Low → Elite) par sept archétypes d'équipes (débit, stabilité, friction, épuisement).
- Repères 2025 : 16,2 % des organisations déploient à la demande, 9,4 % ont un lead time < 1 h, 43,5 % > 1 semaine.
- L'adoption de l'IA est associée à une hausse de l'instabilité des livraisons ; des données d'éditeur (Faros AI) montrent des PR plus grosses (+154 %), une revue plus longue (+91 %) et +9 % de bugs : le Rework Rate sert d'alerte précoce.
- **Règle** : suivre ces métriques service par service par rapport à son propre historique, jamais pour comparer des équipes.

## 2. Taux d'échappement des défauts (DER)

```
DER = défauts découverts en production / total des défauts découverts sur la période × 100
DRE = 100 − DER
```

- Repères (données historiques Capers Jones) : moyenne ~15 % de DER ; meilleures organisations < 5 % (DRE > 95 %, jusqu'à 99 %).
- Les tests dynamiques seuls franchissent rarement 95 % de DRE : il faut aussi inspections et analyse statique.
- Échappements par origine : défauts de spécification ~23 %, bugs de codage ~5 %, **mauvais correctifs ~30 %** (d'où l'importance des tests de non-régression).
- Économie : corriger après livraison coûte ~100× plus cher qu'en conception sur les grands systèmes critiques, ~5× sur les petits systèmes (Boehm et Basili, 2001). Le tableau « IBM 1:10:100 » n'a pas de source primaire traçable : ne pas le citer.

## 3. Couverture, score de mutation, ROI

- **Couverture** : indicateur de zones non testées, pas objectif. Repère SonarQube Clean as You Code : ≥ 80 % sur le **nouveau** code.
- **Score de mutation (MSI)** : prédit mieux la détection réelle de défauts que la couverture. Viser > 70 % sur le domaine cœur, mesuré sur les diffs ou les modules critiques (`types/10-mutation.md`).
- **ROI de l'automatisation** : des analyses Forrester TEI citent ~4,5× sur trois ans (retour en 13 mois en grande entreprise, 18–24 mois en PME), mais la maintenance annuelle coûte 30 à 40 % de l'investissement initial et le ROI peut décliner au-delà de 500 tests si sélecteurs et architecture sont négligés. Conclusion pratique : moins de tests, mieux placés, stables.

## 4. Tests instables (flaky)

Un test instable alterne succès et échec sur un code, une configuration et des données inchangés.

**Loi combinatoire** : avec N tests indépendants ayant chacun une probabilité p d'échec aléatoire, la probabilité qu'un build échoue à tort vaut `1 − (1 − p)^N`.
Exemple : p = 0,5 %, N = 300 → 78 % des builds échouent aléatoirement. Calculer ce chiffre pour le dépôt diagnostiqué : il convainc mieux que tout discours.

**Protocole en trois étapes** (travaux de Google, Microsoft, Meta, Atlassian ; Lam et al., ICSE 2020 ; Parry et al., 2025) :

1. **Filtrer avant fusion** : ~75 % des tests instables le sont dès le jour de leur commit (85 % en incluant les tests modifiés). Exécuter tout test nouveau ou modifié 10 à 20 fois dans la PR avant de l'admettre dans la suite principale.
   - JUnit : `@RepeatedTest(20)` temporaire, ou `mvn -Dsurefire.rerunFailingTestsCount=0 -Dtest=MaClasseIT test` en boucle ;
   - Playwright : `npx playwright test --repeat-each=20 chemin/du/test` ;
   - pytest : `pytest --count=20` (pytest-repeat) ;
   - Vitest/Jest : boucle shell, ou `--retry=0` et relance.
2. **Résoudre les causes racines par grappes** : ~45 % des instabilités E2E viennent d'attentes asynchrones mal gérées (préférer l'auto-attente de Playwright, interdire les `sleep` fixes par règle de lint) ; ~75 % des tests instables partagent une cause d'infrastructure. Classer chaque cas : défaut du test, défaut d'environnement, **vrai bug de concurrence du produit** (ne pas le masquer).
   Causes fréquentes : ordre d'exécution et état partagé ; horloge réelle (`now()`), fuseau, aléa non semé ; ports fixes ; données non isolées entre tests ; attentes fixes ; dépendance réseau externe ; animations UI ; ressources épuisées en CI.
3. **Gouverner la quarantaine avec une date limite** : sortir le test de la porte bloquante (tag `@quarantine`, outils Trunk.io, BuildPulse…) tout en continuant à l'exécuter en non-bloquant ; un propriétaire nommé ; délai de 14 à 30 jours (Microsoft a réduit son instabilité globale de 18 % en six mois avec « corriger ou supprimer sous deux semaines ») ; réintégration après plusieurs exécutions vertes consécutives sans retry.

**Les retries aveugles sont interdits comme solution** : ils masquent de vraies conditions de course qui se produiront en production. Un retry n'est acceptable que comme mesure temporaire, tracée, sur un test en quarantaine.

## 5. Optimiser le temps de CI

Voir `types/21-quality-gates-ci.md` §6 : sharding parallèle, Test Impact Analysis déterministe, sélection prédictive (Meta : coût d'infrastructure de test divisé par deux avec > 95 % de détection conservée).
