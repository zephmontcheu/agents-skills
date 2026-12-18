# Stack Java / JVM (Java, Kotlin, Spring Boot, Quarkus, Android)

> Outils, conventions et commandes concrets pour implémenter chaque type de test dans un projet JVM. À lire avec le fichier du type de test concerné.

## Sommaire
1. Détecter la stack et ses conventions
2. Organisation des tests : Maven et Gradle
3. Outils par type de test
4. Spring Boot : la pyramide sans payer le contexte
5. Quarkus et Micronaut
6. Kotlin
7. Android
8. Couverture, mutation et rapports
9. Commandes utiles
10. Pièges propres à la JVM

---

## 1. Détecter la stack et ses conventions

- `pom.xml` (Maven) ou `build.gradle(.kts)` (Gradle) ; version de Java (`maven.compiler.release`, `java.toolchain`).
- Framework : `spring-boot-starter-*`, `io.quarkus`, `io.micronaut`, Jakarta EE.
- Tests existants : `src/test/java/**/*Test.java` (unitaires), `*IT.java` (intégration), `src/integrationTest/` (Gradle), `src/test/resources/application-test.yml`.
- Moteur : JUnit 4 (`org.junit.Test`) ou JUnit Jupiter (`org.junit.jupiter.api.Test`) ; JUnit 6 (2025) garde l'API Jupiter et demande Java 17+. Ne pas mélanger sans le moteur vintage.
- Signaux de risque : `com.h2database:h2` en scope test avec une prod PostgreSQL/MySQL ; `@SpringBootTest` partout ; `Thread.sleep` dans les tests ; `@Disabled` sans ticket.

## 2. Organisation des tests : Maven et Gradle

**Maven** — séparer les étages :
- **Surefire** (`mvn test`) exécute par défaut `**/Test*.java`, `**/*Test.java`, `**/*Tests.java`, `**/*TestCase.java` → unitaires.
- **Failsafe** (`mvn verify`) exécute `**/IT*.java`, `**/*IT.java`, `**/*ITCase.java` après le packaging → intégration (Testcontainers, `@SpringBootTest`).

```xml
<plugin>
  <artifactId>maven-failsafe-plugin</artifactId>
  <executions><execution><goals><goal>integration-test</goal><goal>verify</goal></goals></execution></executions>
</plugin>
```

**Gradle** — suites de tests dédiées :

```kotlin
testing {
    suites {
        val test by getting(JvmTestSuite::class) { useJUnitJupiter() }
        register<JvmTestSuite>("integrationTest") {
            dependencies { implementation(project()); implementation("org.testcontainers:junit-jupiter") }
            targets { all { testTask.configure { shouldRunAfter(test) } } }
        }
    }
}
tasks.named("check") { dependsOn(testing.suites.named("integrationTest")) }
```

**Tags JUnit 5** pour les usages transverses : `@Tag("smoke")`, `@Tag("regression")`, `@Tag("slow")` ; filtrage `mvn -Dgroups=smoke` ou `useJUnitPlatform { includeTags("smoke") }`.

**Exécution parallèle** (`src/test/resources/junit-platform.properties`) :

```properties
junit.jupiter.execution.parallel.enabled=true
junit.jupiter.execution.parallel.mode.default=concurrent
junit.jupiter.execution.parallel.mode.classes.default=concurrent
```
À activer seulement si les tests sont isolés (pas d'état statique partagé).

## 3. Outils par type de test

| Type | Outils JVM |
|---|---|
| `statique` | Error Prone + NullAway (JSpecify), SpotBugs + FindSecBugs, PMD, Checkstyle, Spotless, SonarQube, **ArchUnit** (règles d'architecture), Semgrep |
| `unitaire` | JUnit Jupiter, **AssertJ**, Mockito (Kotlin : MockK), `@ParameterizedTest` (`@CsvSource`, `@MethodSource`), `Clock` injecté, `@TempDir` |
| `integration` | **Testcontainers** (PostgreSQL, MySQL, Kafka, Redis, LocalStack, MockServer, ToxiProxy…), **WireMock** (`@WireMockTest`), **Awaitility**, Spring `@DataJpaTest`, `@SpringBootTest` + `@ServiceConnection` |
| `contrats` | **Pact JVM** (consumer/provider JUnit 5), Spring Cloud Contract, `buf breaking` (gRPC), Schema Registry (Avro) |
| `api` | **REST Assured**, MockMvc / `MockMvcTester` (AssertJ), WebTestClient, **Karate** (DSL API + perf), Spring GraphQL `HttpGraphQlTester`, Schemathesis (CLI) |
| `e2e` | **Playwright for Java** (`@UsePlaywright`), Selenium 4 + **Selenide**, Cucumber-JVM pour le BDD |
| `visuel` | captures Playwright Java + service (Applitools, Percy) |
| `smoke` / `regression` / `uat` | tags JUnit, Cucumber-JVM, Karate |
| `property-based` | **jqwik** (moteur JUnit Platform), Kotest property (Kotlin) |
| `mutation` | **PITest** + `pitest-junit5-plugin` (incrémental `withHistory`, extensions Arcmutate pour les diffs Git) |
| `fuzzing` | **Jazzer** (`@FuzzTest`, `FuzzedDataProvider`, détecteurs d'injection et de désérialisation) |
| `formel` | **jcstress** (concurrence), JML + OpenJML, KeY, Java PathFinder ; TLA+ (outil Java) pour les protocoles |
| `performance` | **Gatling** (DSL Java/Kotlin), JMeter, k6 (externe), **JMH** (micro-benchmarks), JFR + async-profiler |
| `accessibilite` | axe-core-maven-html (`axe-core-selenium`, `axe-core-playwright`), Pa11y en CLI |
| `i18n` | ICU4J, `java.time`, tests paramétrés par `Locale`, contrôle des `messages_*.properties` |
| `securite` | SpotBugs+FindSecBugs, Semgrep, CodeQL, OWASP Dependency-Check, OSV-Scanner, Trivy, plugin CycloneDX (SBOM), Spring Security Test (`@WithMockUser`, `jwt()`) |
| `donnees` | **Instancio**, **Datafaker**, Test Data Builders |
| `migrations` | Flyway / Liquibase + Testcontainers, Squawk / Atlas en CI |
| `deploiement` | Spring Boot Actuator (`/actuator/health/readiness`, `liveness`), OpenFeature Java SDK, Togglz, Unleash |
| `observabilite` | OpenTelemetry Java agent, Micrometer (Prometheus), Pyroscope Java agent, JFR |
| `chaos` | ToxiProxy (Testcontainers), Resilience4j (tester retries, circuit breaker, bulkhead), Chaos Monkey for Spring Boot |
| `eval-ia` | LangChain4j, Spring AI (modèles simulés en test), Promptfoo en CLI |

## 4. Spring Boot : la pyramide sans payer le contexte

1. **Unitaire pur** (sans Spring) pour le domaine et les services : `new Service(fake, Clock.fixed(...))`. Le plus rapide.
2. **Slices** quand on teste une couche Spring :
   - `@WebMvcTest(Controller.class)` + `MockMvc`/`MockMvcTester` : sérialisation, validation, statuts, sécurité de la couche web ;
   - `@DataJpaTest` + `@AutoConfigureTestDatabase(replace = NONE)` + Testcontainers : repositories ;
   - `@JsonTest` : mapping JSON ; `@RestClientTest` : clients HTTP.
3. **`@SpringBootTest(webEnvironment = RANDOM_PORT)`** + Testcontainers pour les tests d'API et d'intégration complets, en nombre limité.

**Testcontainers avec Spring Boot 3.1+** : `@ServiceConnection` configure automatiquement la datasource ; pour partager un conteneur entre classes, une classe de configuration `@TestConfiguration(proxyBeanMethods = false)` avec des beans `@Bean @ServiceConnection` importée par les tests, ou un conteneur `static` dans une classe de base.

**Cache de contexte** : Spring réutilise le contexte entre classes de test qui ont la même configuration. Il est cassé par chaque combinaison différente de `@MockitoBean` (ex-`@MockBean`, déprécié depuis Spring Boot 3.4), de profils, de propriétés, et par `@DirtiesContext`. Regrouper les configurations ; éviter `@DirtiesContext` ; préférer de vrais beans + WireMock aux `@MockitoBean`.

**Sécurité** : `spring-security-test` → `.with(jwt().authorities(...))`, `@WithMockUser` ; tester explicitement 401, 403 et BOLA.

## 5. Quarkus et Micronaut

- Quarkus : `@QuarkusTest` (application démarrée), **Dev Services** (conteneurs automatiques pour PostgreSQL, Kafka… via Testcontainers), `@QuarkusIntegrationTest` sur l'artefact packagé (y compris natif), `@InjectMock`.
- Micronaut : `@MicronautTest`, Test Resources (conteneurs automatiques).

## 6. Kotlin

- Kotest (styles de spécification, property testing) ou JUnit 5 ; **MockK** au lieu de Mockito (classes finales par défaut) ; `kotlinx-coroutines-test` (`runTest`, temps virtuel) pour le code suspendu ; detekt + ktlint.

## 7. Android

- Unitaires JVM + **Robolectric** (framework Android sur la JVM) ; tests instrumentés **Espresso** ; **Compose UI test** (`createComposeRule`) ; captures **Paparazzi** / **Roborazzi** ; `AccessibilityChecks` ; Gradle Managed Devices et fermes d'appareils ; voir `cibles/mobile.md`.

## 8. Couverture, mutation et rapports

- **JaCoCo** : agent sur Surefire et Failsafe, rapport fusionné (`report-aggregate` ou `jacoco:merge`) ; porte sur le **nouveau code** via SonarQube plutôt que sur le total.
- **PITest** : ciblé sur le domaine (`targetClasses`), `mutationThreshold`, historique pour l'incrémental ; rapport HTML à lire pour les survivants.
- Rapports JUnit XML (`target/surefire-reports`, `target/failsafe-reports`, `build/test-results`) publiés dans la CI.

## 9. Commandes utiles

```bash
mvn test                                   # unitaires (Surefire)
mvn verify                                 # unitaires + intégration (Failsafe), échec si IT rouge
mvn -Dtest=RemiseCalculatorTest test       # une classe
mvn -Dit.test=CommandeRepositoryIT verify  # une classe d'intégration
mvn -Dgroups=smoke verify                  # tag JUnit 5
mvn -DwithHistory test-compile org.pitest:pitest-maven:mutationCoverage
mvn org.owasp:dependency-check-maven:check
mvn org.cyclonedx:cyclonedx-maven-plugin:makeAggregateBom

./gradlew test integrationTest
./gradlew test --tests '*RemiseCalculatorTest'
./gradlew pitest                            # plugin info.solidsoft.pitest
```

Répéter un test pour vérifier sa stabilité : annoter temporairement `@RepeatedTest(20)` à la place de `@Test`, ou boucle shell sur `mvn -Dtest=... test`.

## 10. Pièges propres à la JVM

- **H2 à la place de PostgreSQL/MySQL** : faux négatifs (JSONB, fonctions fenêtrées, casse, verrous). Remplacer par Testcontainers.
- `@SpringBootTest` pour tout → suite lente ; contexte recréé par des `@MockitoBean` disparates.
- `Thread.sleep` pour l'asynchrone → Awaitility.
- `LocalDate.now()` dans le code → injecter `Clock` ; éviter `mockStatic` sur les classes du JDK.
- Mockito sur les objets valeur et le type testé ; `verify()` partout au lieu d'assertions sur le résultat.
- Tests qui dépendent de l'ordre (état `static`, base non nettoyée) révélés par l'exécution parallèle ou `MethodOrderer.Random`.
- Fuseau et locale de la JVM CI différents du poste : fixer `-Duser.timezone=UTC -Duser.language=fr` dans `argLine` si les tests en dépendent, ou mieux, rendre les tests indépendants.
- Conflit JaCoCo / PITest / Mockito inline avec `argLine` : utiliser `@{argLine}` (late property evaluation) dans Surefire.
