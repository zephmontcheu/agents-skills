# Analyse statique, typage et qualité de code (`--type statique`)

> Première ligne de défense, avant toute exécution : linters, vérificateurs de types stricts, analyseurs de bugs et plateformes de qualité continue. Le Testing Trophy en fait le socle parce qu'elle supprime une classe entière de tests triviaux.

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

- **Prouve** : l'absence de certaines classes de défauts sur tout le code analysé (types incompatibles, nullité, ressources non fermées, motifs dangereux, code mort, duplication, complexité), sans écrire un seul cas de test.
- **Ne prouve pas** : que la logique métier est correcte, que le système fonctionne assemblé, ni l'absence de failles qui dépendent de l'exécution.

## 2. Quand l'utiliser — signaux

- Pas de linter ou de configuration stricte ; warnings désactivés en masse.
- TypeScript avec `strict: false`, beaucoup de `any` ; Python sans mypy/pyright ; Java sans Error Prone/SpotBugs/NullAway.
- Code généré par IA en volume (PR larges, style très uniforme).
- Revue de code humaine surchargée.
- Incident causé par un motif qui aurait pu être détecté par une règle (NPE, injection SQL par concaténation, `equals` sur des types différents).

## 3. Pourquoi

- Coût marginal quasi nul une fois configuré ; feedback dans l'éditeur.
- Dépasser 95 % d'efficacité de suppression des défauts (DRE) exige des inspections et de l'analyse statique, les tests dynamiques seuls n'y suffisent pas.
- **Code généré par IA** : il compile et paraît propre, ce qui crée un biais de confiance chez le relecteur ; les mesures publiées en 2026 donnent un taux moyen de réussite sécuritaire de 56 % et une étude USENIX Security 2025 a trouvé que 19,7 % des paquets recommandés par 16 modèles n'existaient pas (risque de *slopsquatting*). Le profil NIST SP 800-218A demande de traiter toute sortie d'IA comme non fiable jusqu'à vérification, avec revue humaine renforcée sur authentification, autorisation, traitement des entrées et cryptographie, et validation de chaque nouvelle dépendance.

## 4. Outils par stack

| Stack | Typage / compilation stricte | Linters, bugs | Style | Qualité continue |
|---|---|---|---|---|
| Java | `-Werror`, `-Xlint:all`, NullAway (+ annotations JSpecify) | Error Prone, SpotBugs (+ FindSecBugs), PMD | Checkstyle, Spotless | SonarQube / SonarCloud |
| Kotlin | compilateur `allWarningsAsErrors` | detekt | ktlint | SonarQube |
| JS / TS | `tsc --noEmit` avec `strict: true`, `noUncheckedIndexedAccess` | ESLint (typescript-eslint « strict-type-checked »), Biome | Prettier, Biome | SonarQube |
| Python | mypy `--strict` ou pyright | Ruff (règles B, S, BLE…), Bandit | Ruff format / Black | SonarQube |
| Go | `go vet` | staticcheck, golangci-lint, gosec | gofmt | SonarQube |
| Rust | `#![deny(warnings)]` | Clippy (`-D warnings`) | rustfmt | — |
| C# | `<Nullable>enable</Nullable>`, `TreatWarningsAsErrors` | Roslyn analyzers, SonarAnalyzer | `dotnet format` | SonarQube |
| C / C++ | `-Wall -Wextra -Werror` | clang-tidy, cppcheck, MISRA (critique) | clang-format | SonarQube, Polyspace |
| Multi | — | Semgrep (règles maison pour les motifs du projet) | — | — |

Règles d'architecture : **ArchUnit** (Java), dependency-cruiser (JS/TS), import-linter (Python).

## 5. Procédure d'implémentation par un agent

1. Inventorier ce qui existe (fichiers de configuration, plugins de build) ; ne pas remplacer un outil en place.
2. Activer d'abord en **mode rapport** sur tout le code pour mesurer le volume d'alertes.
3. Adopter la méthode **Clean as You Code** : portes strictes uniquement sur le code nouveau ou modifié, pour ne pas bloquer une base ancienne. Porte SonarQube par défaut : zéro nouveau bug ou vulnérabilité, note A en fiabilité, sécurité et maintenabilité, duplication maîtrisée, security hotspots revus, couverture ≥ 80 % sur le nouveau code.
4. Corriger en lot les alertes triviales et sûres (formatage, imports) dans un commit séparé, sans mélange avec du fonctionnel.
5. Ajouter des **règles maison** pour les classes de défauts déjà vues en production (Semgrep, ArchUnit), chacune avec un exemple qui doit être signalé.
6. Brancher en pré-commit (rapide) et en CI (complet, bloquant sur le nouveau code).

## 6. Exemples

ArchUnit — interdire au domaine de dépendre de l'infrastructure :

```java
@AnalyzeClasses(packages = "com.acme.shop")
class ArchitectureTest {
    @ArchTest
    static final ArchRule domaine_independant =
        noClasses().that().resideInAPackage("..domain..")
            .should().dependOnClassesThat().resideInAnyPackage("..infrastructure..", "org.springframework..");

    @ArchTest
    static final ArchRule repositories_uniquement_depuis_services =
        classes().that().haveSimpleNameEndingWith("Repository")
            .should().onlyBeAccessed().byAnyPackage("..service..", "..repository..");
}
```

Semgrep — règle maison contre les requêtes concaténées :

```yaml
rules:
  - id: jdbc-concatenation
    languages: [java]
    severity: ERROR
    message: Requête SQL construite par concaténation ; utiliser des paramètres liés.
    pattern-either:
      - pattern: $STMT.executeQuery("..." + $X)
      - pattern: $STMT.execute("..." + $X)
```

Maven — Error Prone + NullAway (extrait) :

```xml
<compilerArgs>
  <arg>-XDcompilePolicy=simple</arg>
  <arg>-Xplugin:ErrorProne -Xep:NullAway:ERROR -XepOpt:NullAway:AnnotatedPackages=com.acme</arg>
</compilerArgs>
```

## 7. Intégration CI

- Pré-commit : formatage + lint rapide sur les fichiers modifiés.
- PR : typage complet, linters, Semgrep, porte SonarQube sur le nouveau code — **bloquant**.
- Nuit : analyse complète (règles lentes, rapport de dette).

## 8. Définition de « fini »

- Les outils tournent en CI et bloquent sur le nouveau code.
- Chaque règle maison a un cas qui la déclenche (test de la règle).
- Le volume d'alertes historiques est connu et suivi, pas ignoré.

## 9. Pièges

- Activer 500 règles d'un coup sur une base ancienne : fatigue, puis désactivation globale.
- `@SuppressWarnings` / `// eslint-disable` sans justification ni ticket.
- Considérer qu'un code qui « passe Sonar » est correct.
- Laisser un agent IA ajouter des dépendances sans vérifier qu'elles existent et qu'elles sont maintenues.

## 10. Dosage par profil

- **Startup** : typage strict + linter + Sonar Clean as You Code + Semgrep règles par défaut.
- **Scale-up** : + règles maison, ArchUnit entre modules, porte par équipe.
- **Régulé** : + MISRA/CERT selon le secteur, outils qualifiés, traçabilité des dérogations.
