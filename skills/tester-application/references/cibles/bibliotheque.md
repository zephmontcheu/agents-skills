# Cible `bibliotheque` — bibliothèques, SDK, CLI, moteurs métier

> Code réutilisé par d'autres : bibliothèques publiées, SDK clients, outils en ligne de commande, moteurs de calcul ou de règles. Le risque principal est de casser les utilisateurs en aval sans le savoir.

## 1. Où se trouvent les risques

- Correction de la logique sur un très large espace d'entrées.
- Compatibilité : API publique (sémantique de version), versions de runtime supportées, plateformes.
- Entrées non fiables (fichiers, arguments, formats).
- Performance (une bibliothèque lente ralentit tous ses utilisateurs).

## 2. Modèle de portefeuille recommandé

**Pyramide** dense : beaucoup d'unitaires rapides, property-based sur les invariants, mutation pour juger la force des tests, quelques tests d'intégration de bout en bout (CLI exécutée, exemple d'utilisation compilé).

## 3. Types par ordre de priorité habituel

| Prio | Type | Pourquoi |
|---|---|---|
| P0 | `statique` + `unitaire` | socle ; la bibliothèque est la spécification exécutable |
| P0 | `property-based` | invariants sur des entrées que personne n'imagine |
| P1 | `mutation` | une bibliothèque se juge à la force de ses tests |
| P1 | Compatibilité d'API publique | détection des changements cassants (japicmp / revapi en Java, `api-extractor` en TS, `cargo-semver-checks` en Rust) |
| P1 | Matrice de versions | runtimes supportés (JDK 17/21/25, Node LTS, Python 3.x) en CI |
| P1 | `fuzzing` | parseurs et formats d'entrée |
| P2 | `performance` (micro-benchmarks JMH, `cargo bench`, Vitest bench) | régressions de performance entre versions |
| P2 | `formel` | algorithmes critiques |

## 4. Points spécifiques pour une CLI

- Tester la CLI comme un utilisateur : exécuter le binaire avec des arguments, vérifier sortie standard, sortie d'erreur et code de retour ; snapshots de la sortie d'aide.
- Entrées hostiles : fichiers absents, permissions, chemins avec espaces et Unicode, entrées énormes, interruption (Ctrl+C).
- Outils : picocli + tests JUnit (Java), `assert_cmd` (Rust), `execa` + Vitest (Node), `typer.testing.CliRunner` / `click.testing` (Python).

## 5. Points spécifiques pour un SDK

- Tester contre l'API réelle simulée (WireMock/MSW) alignée sur la spec, et les contrats (`types/04-contrats.md`).
- Exemples de la documentation compilés et exécutés en CI (ils servent de tests d'intégration).
- Gestion des erreurs, retries et timeouts testés.
