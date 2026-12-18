# Smoke, sanity, retest, régression et recette (UAT) (`--type smoke`)

> Cinq étapes fonctionnelles aux rôles distincts, souvent confondues. Ce ne sont pas de nouveaux niveaux de test mais des **usages** des tests existants, à un moment précis du cycle de livraison.

## Sommaire
1. Les cinq étapes et ce qu'elles prouvent
2. Quand les utiliser — signaux
3. Pourquoi
4. Outils par stack
5. Procédure d'implémentation par un agent
6. Exemples
7. Intégration CI
8. Définition de « fini »
9. Pièges
10. Dosage par profil

---

## 1. Les cinq étapes et ce qu'elles prouvent

| Étape | Question | Portée | Durée |
|---|---|---|---|
| **Smoke** (Build Verification Test) | Le build démarre-t-il et les parcours vitaux répondent-ils ? | Large, superficielle | quelques minutes |
| **Sanity** | Le module ou correctif qu'on vient de livrer est-il cohérent ? | Étroite, ciblée | minutes |
| **Retest** (confirmation) | Le défaut signalé est-il corrigé ? | Le scénario exact du défaut | minutes |
| **Régression** (non-régression) | Le changement a-t-il cassé autre chose ? | Ce qui existait | variable |
| **UAT** (recette utilisateur) | Le produit convient-il aux processus réels des utilisateurs ? | Scénarios métier, environnement proche de la prod | jours |

La régression suit trois stratégies : tout rejouer (coûteux), sélection par impact du changement (Test Impact Analysis), priorisation par risque.

**Ne prouvent pas** : un smoke vert ne dit rien des règles détaillées ; une régression verte ne vaut que ce que valent les tests rejoués ; une UAT n'est pas un test de non-régression automatisé.

## 2. Quand les utiliser — signaux

- Pas de vérification automatique après le build ou après le déploiement → **smoke**.
- Corrections de bugs sans test associé ; bugs qui reviennent → **retest** automatisé et **régression**.
- Les mauvais correctifs s'échappent dans ~30 % des cas (données Capers Jones) → suite de régression automatisée obligatoire.
- Écart entre « ça marche » côté dev et « ça ne convient pas » côté métier → **UAT** formalisée.

## 3. Pourquoi

- Le smoke évite de lancer des campagnes longues sur un build cassé et sert de porte post-déploiement.
- Le retest automatisé, nommé d'après le ticket, transforme chaque bug en protection permanente.
- L'UAT couvre la **validation** (répond au besoin) que les tests techniques ne couvrent pas, et les défauts de spécification qui s'échappent ~5 fois plus que les bugs de code.

## 4. Outils par stack

- **Smoke** : sous-ensemble taggé de tests existants (JUnit `@Tag("smoke")`, Playwright `--grep @smoke`, pytest `-m smoke`), collections Bruno/Newman, k6 smoke (1 utilisateur virtuel, 60 s).
- **Régression** : suites existantes ; sélection par impact (`nx affected`, `bazel query`, Gradle/Develocity Predictive Test Selection, cache Turborepo) — voir `types/21-quality-gates-ci.md`.
- **UAT** : scénarios BDD lisibles par le métier (Cucumber, Karate), gestion de campagnes (Xray, TestRail, Zephyr, Qase), environnement de recette avec données synthétiques.

## 5. Procédure d'implémentation par un agent

1. **Smoke** : sélectionner 5 à 15 vérifications rapides (santé `/actuator/health` ou `/healthz`, connexion, page d'accueil, une lecture et une écriture sur l'objet cœur, une dépendance critique) ; les taguer ; les rendre exécutables contre n'importe quelle URL (`BASE_URL`) avec un compte de test dédié.
2. **Retest / régression** : pour chaque bug corrigé, écrire d'abord le test qui reproduit le défaut (rouge), puis vérifier qu'il passe avec le correctif ; le nommer avec la référence du ticket ; le placer au plus bas niveau capable de le détecter.
3. **Sélection** : configurer la Test Impact Analysis si la suite est longue, avec une exécution complète au moins quotidienne.
4. **UAT** : rédiger avec le métier des scénarios Given/When/Then pour les processus clés ; préparer les données et comptes de recette ; définir des critères d'acceptation et un procès-verbal.

## 6. Exemples

JUnit 5 — test de non-régression nommé d'après le ticket et tag smoke :

```java
@Tag("regression")
@DisplayName("BUG-1287 : un code promo expiré ne doit plus réduire le total")
@Test
void bug_1287_code_promo_expire_ignore() {
    var panier = panierAvec(produit("19.90")).appliquer(codePromo("NOEL", expireLe("2025-12-26")));
    assertThat(panier.total()).isEqualByComparingTo("19.90");
}

@Tag("smoke")
@Test
void la_sante_de_l_application_est_ok() {
    given().baseUri(System.getenv("BASE_URL")).when().get("/actuator/health")
        .then().statusCode(200).body("status", equalTo("UP"));
}
```

Lancer seulement le smoke :

```bash
mvn -Dgroups=smoke verify              # JUnit 5 tags via Surefire/Failsafe
npx playwright test --grep @smoke
pytest -m smoke
```

## 7. Intégration CI

- Smoke : à chaque build (avant les campagnes longues) **et** après chaque déploiement, sur chaque palier canary/blue-green — **bloquant**.
- Régression : PR (sélection par impact) + complète au merge ou chaque nuit.
- UAT : jalon avant mise en production d'une fonctionnalité majeure ; résultats tracés.

## 8. Définition de « fini »

- Un smoke de moins de 5 minutes, exécutable contre n'importe quel environnement.
- Chaque bug corrigé depuis la mise en place a son test de non-régression.
- Les scénarios d'UAT des processus clés existent et ont un critère d'acceptation.

## 9. Pièges

- Un « smoke » de 40 minutes : ce n'est plus un smoke.
- Retest manuel uniquement → le bug revient au prochain refactoring.
- UAT sur des données de production copiées (non-conformité RGPD, `types/18-donnees-de-test.md`).
- Confondre UAT et test système fait par l'équipe technique.

## 10. Dosage par profil

- **Startup** : smoke post-déploiement + un test par bug corrigé.
- **Scale-up** : + sélection par impact, régression complète nocturne, UAT sur les fonctionnalités majeures.
- **Régulé** : + campagnes de recette formelles avec procès-verbaux et traçabilité exigences ↔ tests.
