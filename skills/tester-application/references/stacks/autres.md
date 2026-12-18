# Autres stacks : Go, Rust, .NET, PHP, Ruby, Swift, Dart/Flutter, C/C++

> Correspondance rapide type de test → outils pour les stacks moins détaillées. Les principes et procédures restent ceux des fichiers `types/`.

## Go

| Type | Outils |
|---|---|
| `statique` | `go vet`, staticcheck, golangci-lint, gosec |
| `unitaire` | `go test`, tests par table, testify (optionnel), fakes via interfaces |
| `integration` | testcontainers-go, `httptest`, ToxiProxy |
| `contrats` / `api` | pact-go, Schemathesis |
| `property-based` / `fuzzing` | rapid, gopter ; **fuzzing natif** `go test -fuzz=FuzzX` |
| `mutation` | gremlins, go-mutesting |
| `performance` | `go test -bench`, `pprof`, k6 |
| `formel` | TLA+ pour les protocoles |
| `securite` | govulncheck (avec joignabilité), gosec, OSV-Scanner |
| Commandes | `go test ./... -race -count=1` (détecteur de courses, sans cache) ; `-count=20` pour la stabilité |

## Rust

| Type | Outils |
|---|---|
| `statique` | `cargo clippy -- -D warnings`, rustfmt, `cargo deny` |
| `unitaire` | `cargo test`, `#[cfg(test)]`, mockall, insta (snapshots) |
| `integration` | dossier `tests/`, testcontainers-rs, wiremock-rs |
| `property-based` | proptest, quickcheck |
| `fuzzing` | cargo-fuzz (libFuzzer), afl.rs |
| `mutation` | cargo-mutants |
| `formel` | **Kani**, Shuttle et loom (concurrence), Verus, Creusot, Prusti |
| `performance` | Criterion, `cargo bench`, flamegraph |
| `securite` | `cargo audit` (RustSec), `cargo deny`, audit des blocs `unsafe` |
| Compatibilité | `cargo-semver-checks` |

## .NET (C#, F#)

| Type | Outils |
|---|---|
| `statique` | analyseurs Roslyn, `<Nullable>enable</Nullable>`, `TreatWarningsAsErrors`, SonarAnalyzer |
| `unitaire` | xUnit, NUnit, MSTest ; FluentAssertions / Shouldly ; NSubstitute, Moq ; `TimeProvider` |
| `integration` | `WebApplicationFactory`, Testcontainers for .NET, WireMock.Net, Respawn (nettoyage de base) |
| `contrats` | Pact-Net (5.x, gRPC via plugin) |
| `e2e` | Playwright for .NET, Selenium |
| `property-based` | FsCheck, CsCheck |
| `mutation` | Stryker.NET |
| `fuzzing` | SharpFuzz |
| `performance` | BenchmarkDotNet, NBomber, k6 |
| `securite` | `dotnet list package --vulnerable`, Security Code Scan, Semgrep |
| Desktop | WinAppDriver, FlaUI |

## PHP

PHPUnit, Pest ; PHPStan / Psalm (statique) ; **Infection** (mutation) ; Laravel `RefreshDatabase`, Dusk (navigateur) ; Symfony `WebTestCase`, Panther ; Testcontainers PHP ; `composer audit`.

## Ruby

RSpec, Minitest ; RuboCop, Sorbet/Steep ; FactoryBot ; Capybara + Playwright/Cuprite ; VCR/WebMock ; mutant ; strong_migrations ; bundler-audit, Brakeman.

## Swift (iOS, macOS)

XCTest et Swift Testing ; XCUITest ; swift-snapshot-testing ; SwiftLint ; `xcodebuild test -parallel-testing-enabled YES` ; Accessibility Inspector ; voir `cibles/mobile.md`.

## Dart / Flutter

`flutter_test` (unitaires et widgets), mocktail, golden tests, **Patrol** et `integration_test` (E2E), `flutter analyze` + règles lints strictes, `.arb` + `intl` pour l'i18n.

## C / C++

GoogleTest / GoogleMock, Catch2, Unity/Ceedling, CppUTest ; clang-tidy, cppcheck, MISRA, Polyspace ; **libFuzzer / AFL++ + sanitizers** (ASan, UBSan, MSan, TSan) ; gcov/llvm-cov (couverture, MC/DC avec outils qualifiés) ; Frama-C, CBMC ; Google Benchmark ; voir `cibles/embarque.md`.
