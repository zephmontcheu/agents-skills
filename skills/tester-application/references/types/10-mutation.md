# Mutation testing (`--type mutation`)

> Évaluer la force réelle d'une suite de tests en injectant de petites fautes volontaires (« mutants » : `>` devient `>=`, un booléen est inversé, un appel est supprimé) dans le code. Un mutant qui survit révèle un angle mort des assertions.

## Sommaire
1. Ce que ça prouve (et ne prouve pas)
2. Quand l'utiliser — signaux
3. Pourquoi
4. Outils par stack
5. Procédure d'implémentation par un agent
6. Exemples
7. Intégration CI
8. Définition de « fini »
9. Pièges
10. Dosage par profil

---

## 1. Ce que ça prouve (et ne prouve pas)

- **Prouve** : que les tests détectent des modifications du comportement (score de mutation, MSI = mutants tués / mutants viables).
- **Ne prouve pas** : que le code est correct ni que les tests couvrent les exigences ; certains mutants sont équivalents (aucun test ne peut les tuer car le comportement ne change pas).

## 2. Quand l'utiliser — signaux

- Couverture élevée mais bugs qui passent quand même.
- Domaine cœur critique (calculs, règles, autorisation).
- Code généré par IA accompagné de tests générés par IA (risque de tests qui ne vérifient rien).
- Équipe qui veut une mesure honnête de la qualité des tests, au-delà de la couverture.
- Prérequis : suite unitaire **stable et rapide** (sinon, corriger d'abord).

## 3. Pourquoi

- La couverture dit ce qui est exécuté, jamais ce qui est vérifié : 100 % de couverture peut laisser passer des erreurs métier graves faute d'assertions.
- Plusieurs études empiriques montrent que le score de mutation prédit mieux la détection réelle de défauts que la couverture structurelle.
- Industrialisation : chez Google, le mutation testing tourne sur les diffs de revue de code (6 000 ingénieurs, plus de 14 000 auteurs touchés, environ 30 % des diffs ayant une couverture) — on ne le lance pas sur toute la base à chaque fois.

## 4. Outils par stack

| Stack | Outil | Notes |
|---|---|---|
| Java / Kotlin JVM | PITest (+ `pitest-junit5-plugin`) | modes incrémentaux, analyse sur les fichiers modifiés (extensions Arcmutate pour Git) |
| JS / TS | StrykerJS | `--incremental`, runner Vitest/Jest |
| .NET | Stryker.NET | |
| Scala | Stryker4s | |
| Python | mutmut, cosmic-ray | |
| PHP | Infection | |
| Rust | cargo-mutants | |
| Go | go-mutesting, gremlins | |

## 5. Procédure d'implémentation par un agent

1. Vérifier que la suite unitaire est verte et stable ; mesurer sa durée.
2. **Cibler** : un ou deux packages du domaine cœur, pas toute la base.
3. Lancer une première fois, lire le rapport : mutants survivants groupés par classe et par type de mutateur.
4. Pour chaque survivant : décider s'il est **équivalent** (le marquer/ignorer avec justification) ou s'il révèle un **test manquant** (valeur limite, branche non vérifiée, retour ignoré) ; écrire le test qui le tue.
5. Fixer un seuil réaliste sur le périmètre ciblé (ex. 70 %), puis l'augmenter.
6. Passer en mode **incrémental / sur le diff** pour la CI.

## 6. Exemples

Maven — PITest ciblé sur le domaine :

```xml
<plugin>
  <groupId>org.pitest</groupId>
  <artifactId>pitest-maven</artifactId>
  <configuration>
    <targetClasses><param>com.acme.shop.domain.*</param></targetClasses>
    <targetTests><param>com.acme.shop.domain.*</param></targetTests>
    <mutationThreshold>70</mutationThreshold>
    <timestampedReports>false</timestampedReports>
    <outputFormats><param>HTML</param><param>XML</param></outputFormats>
  </configuration>
  <dependencies>
    <dependency>
      <groupId>org.pitest</groupId>
      <artifactId>pitest-junit5-plugin</artifactId>
      <version><!-- version alignée sur JUnit --></version>
    </dependency>
  </dependencies>
</plugin>
```

```bash
mvn -DwithHistory test-compile org.pitest:pitest-maven:mutationCoverage
```

Lecture d'un survivant typique :

```
RemiseCalculator.java:24  changed conditional boundary  →  SURVIVED
    if (panier.compareTo(SEUIL) > 0)    // mutant : >= 0
```
→ Il manque le test de la valeur limite exacte (panier = 100,00 €). Ajouter ce cas tue le mutant.

StrykerJS (`stryker.config.json`) :

```json
{ "testRunner": "vitest", "mutate": ["src/domain/**/*.ts"], "incremental": true,
  "thresholds": { "high": 80, "low": 60, "break": 60 } }
```

## 7. Intégration CI

- PR : mutation **sur les fichiers modifiés** uniquement (incrémental), non bloquant au début, puis bloquant au-dessous du seuil sur le cœur.
- Nuit ou hebdomadaire : run complet du périmètre cœur, tendance suivie.

## 8. Définition de « fini »

- Score mesuré sur le domaine cœur, seuil défini et tenu.
- Mutants équivalents documentés.
- Exécution incrémentale en CI sous quelques minutes.

## 9. Pièges

- Lancer sur toute la base : heures de calcul, rapport illisible, abandon.
- Viser 100 % : les mutants équivalents rendent l'objectif absurde.
- Tuer des mutants avec des assertions sur l'implémentation au lieu du comportement.
- Suite instable : faux mutants tués ou survivants.

## 10. Dosage par profil

- **Startup** : ponctuel, pour juger la qualité des tests du module le plus critique.
- **Scale-up** : incrémental sur les diffs du domaine cœur, seuil > 70 %.
- **Régulé** : sur tout le code critique, rapport archivé.
