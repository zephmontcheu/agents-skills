# Expérimentation en production : A/B testing et tests multivariés (`--type ab`)

> Valider l'impact produit d'un changement sur de vrais utilisateurs, avec des garde-fous statistiques. Sans eux, un A/B test produit des conclusions fausses avec beaucoup d'assurance.

## Sommaire
1. Ce que ça prouve (et ne prouve pas)
2. Quand l'utiliser — signaux
3. Pourquoi : les garde-fous
4. Outils
5. Procédure d'implémentation par un agent
6. Exemples
7. Intégration
8. Définition de « fini »
9. Pièges
10. Dosage par profil

---

## 1. Ce que ça prouve (et ne prouve pas)

- **Prouve** : l'effet causal d'une variante sur une métrique, avec une incertitude quantifiée, si l'assignation est saine.
- **Ne prouve pas** : la correction technique de la variante (tests en amont), ni les effets à long terme hors fenêtre d'observation.

## 2. Quand l'utiliser — signaux

- Décisions produit à fort enjeu (tarification, onboarding, paiement, recommandations).
- Feature flags et analytique déjà en place.
- Trafic suffisant pour atteindre la puissance statistique visée.

## 3. Pourquoi : les garde-fous

- **Sample Ratio Mismatch (SRM)** : premier contrôle de validité ; test du chi-carré sur la répartition observée ; p < 0,01 → la répartition diverge de celle prévue (biais de routage, unité d'assignation différente du dénominateur de la métrique, perte d'événements) et **les résultats ne sont pas interprétables**.
- **Tests séquentiels** : autorisent le suivi continu sans biais de « peeking ».
- **CUPED** : réduction de variance par les données pré-expérimentales, convergence plus rapide.
- **Tests A/A** : vérifient l'infrastructure d'assignation.
- **Comparaisons multiples** : corrections Bonferroni ou Benjamini-Hochberg.
- **Switchback** : quand les effets de réseau contaminent les groupes (places de marché, logistique).

## 4. Outils

- **GrowthBook** : open source, warehouse-native (les données personnelles restent dans votre entrepôt), SRM, séquentiel, CUPED.
- **Statsig** : plateforme gérée, désormais propriété d'OpenAI.
- Autres : Optimizely, Eppo, LaunchDarkly Experimentation, Unleash (variantes).
- Analyse : SQL dans l'entrepôt, `scipy.stats` / `statsmodels` pour les contrôles.

## 5. Procédure d'implémentation par un agent

1. **Écrire le plan d'expérience avant de lancer** : hypothèse, métrique principale, métriques garde-fous (erreurs, latence, désabonnements), unité d'assignation (utilisateur, compte, session), taille d'échantillon et durée (puissance), règle de décision.
2. **Assignation déterministe** (hachage de l'identifiant + clé d'expérience) ; exposition journalisée au moment où l'utilisateur voit réellement la variante.
3. **Tests automatisés de l'infrastructure** : répartition attendue sur un grand échantillon simulé ; stabilité de l'assignation (même utilisateur → même variante) ; les deux variantes fonctionnent (tests des deux états du flag).
4. **Lancer un A/A** sur une nouvelle infrastructure.
5. **Contrôler le SRM** automatiquement chaque jour ; arrêter l'analyse si SRM.
6. Analyser avec la méthode prévue (séquentiel ou horizon fixe), CUPED si disponible ; documenter la décision.

## 6. Exemples

Java — stabilité et répartition de l'assignation :

```java
@Test
void l_assignation_est_stable_et_equilibree() {
    var assignateur = new Assignateur("exp-onboarding-v2", List.of("controle", "variante"));
    assertThat(assignateur.variante("user-42")).isEqualTo(assignateur.variante("user-42"));

    Map<String, Long> repartition = IntStream.range(0, 100_000).mapToObj(i -> "user-" + i)
        .collect(groupingBy(assignateur::variante, counting()));
    assertThat(repartition.get("variante") / 100_000.0).isCloseTo(0.5, within(0.01));
}
```

Python — contrôle SRM :

```python
from scipy.stats import chisquare
observes = [50_412, 49_102]          # expositions par groupe
attendus = [sum(observes) / 2] * 2
p = chisquare(observes, attendus).pvalue
assert p >= 0.01, f"SRM détecté (p={p:.2e}) : résultats non interprétables"
```

## 7. Intégration

- Plans d'expérience versionnés ; contrôles SRM automatisés et alertés.
- Flags d'expérience avec propriétaire et date de fin ; nettoyage du code perdant.

## 8. Définition de « fini »

- Plan écrit avant le lancement ; assignation testée ; SRM surveillé ; décision documentée.

## 9. Pièges

- Regarder les résultats chaque jour et s'arrêter dès que « c'est significatif » (peeking) sans méthode séquentielle.
- Ignorer un SRM.
- Changer la métrique principale après coup.
- Échantillon trop petit pour la taille d'effet attendue.

## 10. Dosage par profil

- **Startup** : souvent prématuré (trafic insuffisant) ; préférer tests d'utilisabilité et analytique qualitative.
- **Scale-up** : plateforme d'expérimentation avec SRM, séquentiel et CUPED.
- **Régulé** : + revue éthique et juridique des expériences sur des utilisateurs (consentement, équité).
