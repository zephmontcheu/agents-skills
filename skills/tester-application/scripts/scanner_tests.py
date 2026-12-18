#!/usr/bin/env python3
"""Scanne une code base pour décider quels types de tests elle mérite, et pourquoi.

Sortie : stack et frameworks, cibles probables, tests existants classés par niveau,
outils de test présents, CI, signaux de risque (avec fichier:ligne), types de tests
recommandés avec priorité et raisons, modèle de portefeuille et profil suggérés.

Usage :
    python scanner_tests.py <racine> [--perimetre <sous-dossier>] [--json]

Aucune dépendance externe. Lecture seule : rien du dépôt analysé n'est exécuté.
C'est une heuristique : l'agent confirme chaque signal en lisant le code.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

IGNORER = {".git", "node_modules", "vendor", ".venv", "venv", "env", "__pycache__", "dist",
           "build", "target", ".next", ".nuxt", ".gradle", "Pods", ".idea", ".vscode",
           "coverage", ".terraform", "bin", "obj", ".dart_tool", ".expo", ".mvn", "out",
           ".pytest_cache", ".mypy_cache", ".ruff_cache", "site-packages", ".turbo", ".svelte-kit"}
TAILLE_MAX = 512 * 1024
FICHIERS_MAX = 30000
LECTURES_MAX = 8000
EXEMPLES_MAX = 5

LANGAGES = {
    ".java": "Java", ".kt": "Kotlin", ".kts": "Kotlin", ".scala": "Scala", ".groovy": "Groovy",
    ".py": "Python", ".js": "JavaScript", ".mjs": "JavaScript", ".cjs": "JavaScript", ".jsx": "JavaScript",
    ".ts": "TypeScript", ".tsx": "TypeScript", ".vue": "Vue", ".svelte": "Svelte",
    ".go": "Go", ".rs": "Rust", ".cs": "C#", ".fs": "F#", ".php": "PHP", ".rb": "Ruby",
    ".swift": "Swift", ".m": "Objective-C", ".dart": "Dart", ".c": "C", ".h": "C/C++",
    ".cpp": "C++", ".cc": "C++", ".hpp": "C++",
}
CODE = set(LANGAGES)
CONFIG_LUES = {".yml", ".yaml", ".json", ".properties", ".toml", ".xml", ".gradle", ".cfg", ".ini", ".sql", ".tf"}

MANIFESTES = {"package.json", "requirements.txt", "requirements-dev.txt", "pyproject.toml", "Pipfile",
              "setup.py", "setup.cfg", "pom.xml", "build.gradle", "build.gradle.kts", "Gemfile",
              "composer.json", "go.mod", "Cargo.toml", "pubspec.yaml", "Podfile", "Package.swift"}

# --- Frameworks applicatifs → cibles ---------------------------------------------------------
FRAMEWORKS = [
    (r"spring-boot", "Spring Boot", {"api"}), (r"io\.quarkus", "Quarkus", {"api"}),
    (r"io\.micronaut", "Micronaut", {"api"}), (r"jakarta\.ws\.rs|javax\.ws\.rs", "JAX-RS", {"api"}),
    (r"\"next\"", "Next.js", {"web", "api"}), (r"\"nuxt\"", "Nuxt", {"web"}),
    (r"\"react\"", "React", {"web"}), (r"\"vue\"", "Vue", {"web"}), (r"@angular/core", "Angular", {"web"}),
    (r"@sveltejs/kit|\"svelte\"", "Svelte", {"web"}),
    (r"\"express\"", "Express", {"api"}), (r"@nestjs/core", "NestJS", {"api"}), (r"\"fastify\"", "Fastify", {"api"}),
    (r"(?i)\bdjango\b", "Django", {"web", "api"}), (r"(?i)\bfastapi\b", "FastAPI", {"api"}),
    (r"(?i)\bflask\b", "Flask", {"web", "api"}),
    (r"gin-gonic/gin|labstack/echo|gofiber/fiber|go-chi/chi", "Go web", {"api"}),
    (r"\baxum\b|\bactix-web\b|\brocket\b", "Rust web", {"api"}),
    (r"Microsoft\.AspNetCore", "ASP.NET Core", {"api", "web"}),
    (r"\brails\b", "Rails", {"web", "api"}), (r"laravel/framework", "Laravel", {"web", "api"}),
    (r"\"electron\"", "Electron", {"desktop"}), (r"@tauri-apps|tauri\s*=", "Tauri", {"desktop"}),
    (r"org\.openjfx|javafx", "JavaFX", {"desktop"}),
    (r"\"react-native\"", "React Native", {"mobile"}), (r"\"expo\"", "Expo", {"mobile"}),
    (r"com\.android\.application", "Android", {"mobile"}), (r"(?m)^\s*flutter:", "Flutter", {"mobile"}),
    (r"(?i)\bopenai\b|anthropic|google-genai|@google/genai|mistralai|litellm|ollama", "SDK LLM", {"ia"}),
    (r"(?i)langchain|langgraph|langchain4j|spring-ai|llama[-_]?index", "Orchestration LLM", {"ia"}),
    (r"(?i)modelcontextprotocol|fastmcp|mcp-sdk", "MCP", {"ia"}),
    (r"(?i)pgvector|qdrant|weaviate|pinecone|chromadb|lancedb|milvus|faiss", "Base vectorielle (RAG)", {"ia"}),
]

# --- Outils de test et de qualité présents ---------------------------------------------------
OUTILS = {
    "JUnit 5/6": r"junit-jupiter|org\.junit\.jupiter", "JUnit 4": r"<artifactId>junit</artifactId>|junit:junit:4",
    "TestNG": r"org\.testng", "Mockito": r"mockito", "MockK": r"io\.mockk", "AssertJ": r"assertj",
    "Testcontainers": r"testcontainers", "WireMock": r"wiremock", "MSW": r"\"msw\"", "REST Assured": r"rest-assured",
    "Pact": r"au\.com\.dius\.pact|@pact-foundation|pact-python|pact-jvm|\bpact\b", "Spring Cloud Contract": r"spring-cloud-contract", "Karate": r"karate",
    "jqwik": r"jqwik", "PITest": r"pitest", "JaCoCo": r"jacoco", "Jazzer": r"jazzer", "ArchUnit": r"archunit",
    "jcstress": r"jcstress", "JMH": r"jmh-core", "Gatling": r"gatling", "JMeter": r"jmeter",
    "Awaitility": r"awaitility", "Instancio": r"instancio", "Datafaker": r"datafaker",
    "Selenium": r"selenium", "Selenide": r"selenide", "Playwright": r"playwright",
    "Cypress": r"\"cypress\"", "Jest": r"\"jest\"", "Vitest": r"\"vitest\"", "Mocha": r"\"mocha\"",
    "Testing Library": r"@testing-library", "Supertest": r"supertest", "StrykerJS/.NET": r"stryker",
    "fast-check": r"fast-check", "Storybook": r"@storybook", "Chromatic": r"chromatic", "Percy": r"percy",
    "Applitools": r"applitools", "axe-core": r"axe-core|jest-axe|vitest-axe|cypress-axe",
    "Pa11y": r"pa11y", "Lighthouse CI": r"@lhci|lighthouse", "Cucumber": r"cucumber",
    "pytest": r"(?i)\bpytest\b", "Hypothesis": r"(?i)\bhypothesis\b", "mutmut": r"mutmut",
    "Locust": r"(?i)\blocust\b", "Schemathesis": r"schemathesis", "factory_boy": r"factory[-_]boy",
    "Faker": r"(?i)faker", "DeepEval": r"deepeval", "RAGAS": r"(?i)\bragas\b", "Promptfoo": r"promptfoo",
    "Robolectric": r"robolectric", "Espresso": r"espresso", "Detox": r"\"detox\"", "Maestro": r"maestro",
    "Appium": r"appium", "Flyway": r"flyway", "Liquibase": r"liquibase", "Alembic": r"(?i)alembic",
    "ToxiProxy": r"toxiproxy", "Resilience4j": r"resilience4j",
    "Error Prone": r"errorprone|error_prone", "SpotBugs": r"spotbugs", "PMD": r"maven-pmd|\bpmd\b",
    "Checkstyle": r"checkstyle", "Spotless": r"spotless", "ESLint": r"\"eslint\"", "Biome": r"@biomejs",
    "Ruff": r"(?i)\bruff\b", "mypy": r"(?i)\bmypy\b", "pyright": r"pyright", "SonarQube": r"sonar",
    "OpenTelemetry": r"opentelemetry", "Micrometer": r"micrometer", "Sentry": r"(?i)sentry",
    "OpenFeature/flags": r"(?i)openfeature|unleash|launchdarkly|growthbook|flagsmith|togglz|ff4j",
}

# --- Signaux dans le code de production (motif, description) --------------------------------
SIGNAUX = {
    "bdd_relationnelle": (r"@Entity\b|@Table\(|JdbcTemplate|@Query\(|EntityManager|sqlalchemy|models\.Model\b|"
                          r"PrismaClient|TypeORM|@Entity\(\)|knex\(|sequelize|gorm\.|sqlx::|diesel::|database/sql",
                          "accès à une base relationnelle"),
    "sql_specifique": (r"(?i)nativeQuery\s*=\s*true|jsonb|ON CONFLICT|FOR UPDATE|OVER\s*\(\s*PARTITION|"
                       r"RETURNING\s+\w|ILIKE|array_agg|::json", "SQL spécifique au moteur (JSONB, verrous, fonctions fenêtrées…)"),
    "http_sortant": (r"@FeignClient|RestTemplate|WebClient\.|RestClient\.|OkHttpClient|Retrofit|HttpClient\.new|"
                     r"axios\.|\bfetch\(|requests\.(get|post|put|delete)|httpx\.|http\.NewRequest|reqwest::",
                     "appels HTTP sortants vers d'autres services"),
    "broker": (r"(?i)@KafkaListener|KafkaTemplate|kafkajs|confluent_kafka|@RabbitListener|amqp|@JmsListener|"
               r"\bsqs\b|SqsClient|nats\.|pulsar", "files de messages / événements"),
    "cache": (r"(?i)RedisTemplate|ioredis|\bredis\b|Jedis|Lettuce|memcached|@Cacheable", "cache (Redis…)"),
    "api_exposee": (r"@RestController|@Controller\b|@(Get|Post|Put|Delete|Patch|Request)Mapping|@Path\(\"|"
                    r"router\.(get|post|put|delete|patch)\(|app\.(get|post|put|delete|patch)\(|"
                    r"@(app|router)\.(get|post|put|delete|patch)\(|@Controller\(|@QueryMapping|@MutationMapping|"
                    r"http\.HandleFunc|\.GET\(\"|urlpatterns", "routes d'API exposées"),
    "auth": (r"SecurityFilterChain|@PreAuthorize|@Secured|spring-security|passport\.|next-auth|NextAuth|"
             r"(?i:oauth2?|jwt|keycloak)|@login_required|IsAuthenticated", "authentification / autorisation"),
    "multi_tenant": (r"(?i)tenant_?id|organi[sz]ation_?id|\btenant\b", "multi-locataire (tenant)"),
    "paiement": (r"(?i)\bstripe\b|adyen|paypal|braintree|mollie|checkout\.com", "paiement"),
    "donnees_perso": (r"(?i)\b(email|e_mail|phone|telephone|téléphone|birth_?date|date_?naissance|dateNaissance|"
                      r"iban|adresse|address|social_security|numero_secu)\b", "données personnelles"),
    "calcul_monetaire": (r"BigDecimal|Decimal\(|(?i:\b(montant|amount|price|prix|tva|vat|discount|remise)\b)",
                         "calculs monétaires ou règles de prix"),
    "parsing": (r"ObjectInputStream|readObject\(|pickle\.loads?|yaml\.load\(|XMLInputFactory|DocumentBuilder|"
                r"MultipartFile|UploadFile|multer|\bparse[A-Z_(]|(?i:deserializ)", "parsing / désérialisation / upload"),
    "concurrence": (r"CompletableFuture|ExecutorService|synchronized\s*\(|ReentrantLock|@Async\b|AtomicReference|"
                    r"go func\(|tokio::spawn|asyncio\.gather|threading\.Thread|Promise\.all\(", "concurrence / asynchronisme"),
    "temps": (r"LocalDate(Time)?\.now\(|Instant\.now\(|new Date\(\)|datetime\.now\(|time\.Now\(\)|Date\.now\(\)",
              "horloge réelle lue directement (à injecter pour des tests déterministes)"),
    "llm": (r"(?i)openai|anthropic|ChatClient|ChatLanguageModel|langchain|genai\.|llama_index|embedding",
            "appels LLM / RAG / agents"),
    "flags": (r"(?i)openfeature|unleash|launchdarkly|growthbook|flagsmith|togglz|isEnabled\(\"", "feature flags"),
    "observabilite": (r"(?i)opentelemetry|micrometer|prometheus|@Timed|sentry|datadog|newrelic", "observabilité"),
    "resilience": (r"(?i)resilience4j|@Retry|@CircuitBreaker|@Retryable|tenacity|polly|circuit.?breaker",
                   "mécanismes de résilience (retries, circuit breakers)"),
}

# --- Classement des fichiers de test ---------------------------------------------------------
NOM_TEST = re.compile(r"(Test|Tests|TestCase|IT|ITCase|Spec)\.(java|kt|scala|groovy|cs|php|swift)$|"
                      r"\.(test|spec|e2e|cy)\.(t|j)sx?$|^test_.*\.py$|_test\.(py|go|rb|dart)$|_spec\.rb$")
DOSSIER_TEST = re.compile(r"(^|/)(src/test|src/integrationTest|src/androidTest|src/gatling|src/jmh|tests?|__tests__|spec|"
                          r"e2e|cypress|playwright|integration_test)(/|$)")
DOSSIER_PERF = re.compile(r"(^|/)(perf|performance|load-?tests?|k6|gatling|jmeter|benchmarks?)(/|$)")

CATEGORIES = [
    ("perf", re.compile(r"k6/http|extends Simulation|from locust|@Benchmark|import http from ['\"]k6")),
    ("fuzzing", re.compile(r"@FuzzTest|fuzz_target!|func Fuzz\w+\(|import atheris|FuzzedDataProvider")),
    ("property-based", re.compile(r"@Property\b|fc\.assert|fc\.property|@given\(|proptest!|forAll\(")),
    ("contrats", re.compile(r"@Pact\b|PactDslWithProvider|@pact-foundation|from pact import|@Provider\(|"
                            r"pactWith|PactV3|consumer_pact")),
    ("e2e", re.compile(r"@playwright/test|com\.microsoft\.playwright|from playwright|cy\.visit|WebDriver|"
                       r"selenide|@UsePlaywright|XCUIApplication|Espresso|by\.id\(|appium|maestro|detox")),
    ("integration", re.compile(r"@SpringBootTest|@Testcontainers|testcontainers|@DataJpaTest|@QuarkusTest|"
                               r"@MicronautTest|WebApplicationFactory|TestClient\(|supertest|@WireMockTest|"
                               r"pytest\.mark\.integration|@pytest\.mark\.django_db|setupServer\(|httptest\.NewServer|"
                               r"RestAssured|given\(\)\.port")),
]
INSTABILITE = re.compile(r"Thread\.sleep\(|time\.sleep\(|waitForTimeout\(|cy\.wait\(\d|setTimeout\(|"
                         r"Sleep\(|sleep\(\d")
DESACTIVE = re.compile(r"@Disabled|@Ignore\b|\b(it|test|describe)\.skip\(|\bxit\(|\bxdescribe\(|"
                       r"pytest\.mark\.skip|t\.Skip\(|\[Fact\(Skip")
ASSERTION = re.compile(r"assert|expect\(|should|verify\(|check\(|toBe|toEqual|Assertions\.|then\(\)")


def parcourir(racine: Path):
    n = 0
    for dossier, sous, fichiers in os.walk(racine):
        sous[:] = [d for d in sous if d not in IGNORER and not d.startswith(".cache")]
        for f in fichiers:
            n += 1
            if n > FICHIERS_MAX:
                return
            yield Path(dossier) / f


def lire(p: Path) -> str:
    try:
        if p.is_symlink() or not p.is_file():  # ni lien symbolique, ni FIFO/périphérique
            return ""
        with open(p, "rb") as f:
            brut = f.read(TAILLE_MAX + 1)
        if len(brut) > TAILLE_MAX:
            return ""
        return brut.decode("utf-8", errors="ignore")
    except OSError:
        return ""


def ligne_de(contenu: str, pos: int) -> int:
    return contenu.count("\n", 0, pos) + 1


def est_test(rel: str, nom: str) -> bool:
    if "src/main/" in rel:
        return False
    return bool(NOM_TEST.search(nom) or DOSSIER_TEST.search(rel) or DOSSIER_PERF.search(rel))


def categoriser(rel: str, nom: str, contenu: str) -> str:
    bas = rel.lower()
    if DOSSIER_PERF.search(bas) or re.search(r"(^|/)src/(gatling|jmh)/", bas) or nom.endswith(".jmx"):
        return "perf"
    for cat, motif in CATEGORIES:
        if motif.search(contenu):
            return cat
    if re.search(r"(^|/)(e2e|cypress|playwright|src/androidtest|uitests?)(/|$)", bas) or ".e2e." in nom or ".cy." in nom:
        return "e2e"
    if re.search(r"(IT|ITCase)\.(java|kt)$", nom) or re.search(r"(^|/)(integration|integrationtest|it)(/|$)", bas):
        return "integration"
    return "unitaire"


def analyser(racine: Path) -> dict:
    langages_src: Counter = Counter()
    langages_tests: Counter = Counter()
    cibles: dict = defaultdict(set)
    frameworks: set = set()
    outils: set = set()
    infra: set = set()
    ci: dict = {"systemes": set(), "lance_tests": False, "non_bloquant": [], "fichiers": []}
    signaux: dict = defaultdict(list)
    tests_par_cat: Counter = Counter()
    exemples_tests: dict = defaultdict(list)
    tests_instables: list = []
    tests_desactives: list = []
    tests_sans_assertion: list = []
    migrations: set = set()
    i18n: set = set()
    specs: list = []
    dockerfiles = 0
    services = set()
    lectures = 0
    nb_src = 0

    def signal(cle: str, rel: str, ligne: int | None = None):
        if len(signaux[cle]) < EXEMPLES_MAX:
            ref = f"{rel}:{ligne}" if ligne else rel
            if ref not in signaux[cle]:
                signaux[cle].append(ref)

    for p in parcourir(racine):
        rel = p.relative_to(racine).as_posix()
        nom = p.name
        ext = p.suffix.lower()
        test = est_test(rel, nom)

        # Manifestes
        if nom in MANIFESTES:
            c = lire(p)
            parent = str(Path(rel).parent)
            if nom in ("pom.xml", "build.gradle", "build.gradle.kts", "package.json", "pyproject.toml", "go.mod", "Cargo.toml"):
                services.add(parent)
            for motif, etiquette, cs in FRAMEWORKS:
                if re.search(motif, c):
                    frameworks.add(etiquette)
                    for x in cs:
                        cibles[x].add(f"{etiquette} ({rel})")
            for etiquette, motif in OUTILS.items():
                if re.search(motif, c):
                    outils.add(etiquette)
            if re.search(r"h2database|hsqldb", c) and re.search(r"postgresql|mysql|mariadb|mssql|oracle", c):
                signal("h2_en_test", rel)
            for cle in ("paiement", "broker", "cache", "llm", "flags", "observabilite", "resilience"):
                if re.search(SIGNAUX[cle][0], c):
                    signal(cle, rel)

        # Configs d'outils
        if nom in (".eslintrc", ".eslintrc.js", ".eslintrc.json", ".eslintrc.cjs", "eslint.config.js", "eslint.config.mjs"):
            outils.add("ESLint")
        if nom in ("biome.json", "biome.jsonc"):
            outils.add("Biome")
        if nom in ("ruff.toml", ".ruff.toml"):
            outils.add("Ruff")
        if nom in ("mypy.ini", ".mypy.ini"):
            outils.add("mypy")
        if nom in ("checkstyle.xml",):
            outils.add("Checkstyle")
        if nom == "sonar-project.properties":
            outils.add("SonarQube")
        if nom in ("playwright.config.ts", "playwright.config.js"):
            outils.add("Playwright")
        if nom.startswith("vitest.config"):
            outils.add("Vitest")
        if nom.startswith("jest.config"):
            outils.add("Jest")
        if nom.startswith("cypress.config"):
            outils.add("Cypress")
        if nom.startswith("stryker.conf") or nom == "stryker.config.json":
            outils.add("StrykerJS/.NET")
        if nom == "tsconfig.json":
            c = lire(p)
            if re.search(r"\"strict\"\s*:\s*true", c):
                outils.add("TypeScript strict")
            else:
                signal("ts_non_strict", rel)

        # Migrations, i18n, specs
        if re.search(r"(^|/)(db/migration|db/changelog|alembic/versions|prisma/migrations|migrations)(/|$)", rel):
            migrations.add(re.sub(r"/[^/]*$", "", rel))
        if re.search(r"messages(_[a-z]{2}(_[A-Z]{2})?)?\.properties$", nom) or re.search(r"(^|/)(locales?|i18n|lang)/", rel) \
                or ext in (".po", ".arb") or nom == "Localizable.strings":
            i18n.add(rel)
        if re.search(r"(openapi|swagger)[^/]*\.(ya?ml|json)$", nom, re.I) or ext in (".graphql", ".gql", ".proto") \
                or re.search(r"asyncapi[^/]*\.(ya?ml|json)$", nom, re.I):
            specs.append(rel)
            cibles["api"].add(f"contrat d'interface ({rel})")

        # Mobile / desktop
        if nom == "AndroidManifest.xml":
            cibles["mobile"].add(f"Android ({rel})")
        if rel.endswith(".xcodeproj/project.pbxproj"):
            cibles["mobile"].add(f"projet Xcode ({rel})")
        if nom in ("tauri.conf.json", "tauri.conf.json5"):
            cibles["desktop"].add(f"Tauri ({rel})")
        if ext in (".csproj",) and re.search(r"UseWPF|UseWindowsForms|<OutputType>WinExe", lire(p)):
            cibles["desktop"].add(f".NET desktop ({rel})")

        # Infrastructure
        if nom == "Dockerfile" or nom.endswith(".Dockerfile"):
            infra.add("Docker")
            dockerfiles += 1
        if nom in ("docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"):
            infra.add("Docker Compose")
        if nom == "Chart.yaml":
            infra.add("Helm")
        if ext == ".tf":
            infra.add("Terraform")
        if ext in (".yaml", ".yml") and not rel.startswith(".github/"):
            c = lire(p)
            if re.search(r"^kind:\s*(Deployment|StatefulSet|Rollout|DaemonSet)", c, re.M):
                infra.add("Kubernetes")
            if re.search(r"^kind:\s*Rollout", c, re.M) or "flagger.app" in c:
                infra.add("Progressive delivery (Argo Rollouts/Flagger)")
            if "chaos-mesh.org" in c or "litmuschaos" in c:
                outils.add("Chaos Mesh/Litmus")

        # CI
        if rel.startswith(".github/workflows/") or nom in (".gitlab-ci.yml", "Jenkinsfile", "azure-pipelines.yml",
                                                             "bitbucket-pipelines.yml", ".circleci"):
            c = lire(p)
            ci["systemes"].add("GitHub Actions" if rel.startswith(".github/") else nom)
            ci["fichiers"].append(rel)
            if re.search(r"mvn|gradlew?|npm (run )?test|pnpm|yarn test|vitest|jest|pytest|go test|cargo test|"
                         r"dotnet test|playwright|tox|nox", c):
                ci["lance_tests"] = True
            for m in re.finditer(r"continue-on-error:\s*true|allow_failure:\s*true|\|\|\s*true", c):
                ci["non_bloquant"].append(f"{rel}:{ligne_de(c, m.start())}")
            if "sonar" in c.lower():
                outils.add("SonarQube")
            for motif, et in (("semgrep", "Semgrep"), ("codeql", "CodeQL"), ("gitleaks", "gitleaks"),
                              ("trivy", "Trivy"), ("osv-scanner", "OSV-Scanner"), ("zap", "OWASP ZAP"),
                              ("k6 ", "k6"), ("dependency-check", "OWASP Dependency-Check"), ("squawk", "Squawk")):
                if motif in c.lower():
                    outils.add(et)
        if nom in ("dependabot.yml", "renovate.json", ".renovaterc", "renovate.json5"):
            outils.add("Dependabot/Renovate")

        # Code source et tests
        if ext not in CODE and not (test and ext in (".js", ".ts", ".jmx", ".feature")):
            continue
        if ext == ".feature":
            tests_par_cat["bdd (gherkin)"] += 1
            continue
        if test:
            langages_tests[LANGAGES.get(ext, ext)] += 1
            if lectures >= LECTURES_MAX:
                tests_par_cat["unitaire"] += 1
                continue
            c = lire(p)
            lectures += 1
            cat = categoriser(rel, nom, c)
            tests_par_cat[cat] += 1
            if len(exemples_tests[cat]) < 3:
                exemples_tests[cat].append(rel)
            for m in INSTABILITE.finditer(c):
                if len(tests_instables) < 15:
                    tests_instables.append(f"{rel}:{ligne_de(c, m.start())}")
                break
            for m in DESACTIVE.finditer(c):
                if len(tests_desactives) < 15:
                    tests_desactives.append(f"{rel}:{ligne_de(c, m.start())}")
                break
            if c and not ASSERTION.search(c) and len(tests_sans_assertion) < 10:
                tests_sans_assertion.append(rel)
            continue

        nb_src += 1
        langages_src[LANGAGES[ext]] += 1
        if ext in (".tsx", ".jsx", ".vue", ".svelte"):
            cibles["web"].add(f"composants UI ({rel.split('/')[0]})")
            signal("ui", rel)
        if lectures >= LECTURES_MAX:
            continue
        c = lire(p)
        lectures += 1
        for cle, (motif, _desc) in SIGNAUX.items():
            m = re.search(motif, c)
            if m:
                signal(cle, rel, ligne_de(c, m.start()))

    # Templates serveur → web
    if "web" not in cibles and any(f in frameworks for f in ("Django", "Rails", "Laravel")):
        cibles["web"].add("framework serveur avec vues")
    if "llm" in signaux:
        cibles["ia"].add(f"appels LLM ({signaux['llm'][0]})")
    if not cibles and nb_src:
        cibles["bibliotheque"].add("aucun point d'entrée applicatif détecté (bibliothèque, CLI ou moteur)")

    return synthese(racine, langages_src, langages_tests, cibles, frameworks, outils, infra, ci, signaux,
                    tests_par_cat, exemples_tests, tests_instables, tests_desactives, tests_sans_assertion,
                    migrations, i18n, specs, dockerfiles, services, nb_src)


def synthese(racine, langages_src, langages_tests, cibles, frameworks, outils, infra, ci, signaux,
             tests_par_cat, exemples_tests, tests_instables, tests_desactives, tests_sans_assertion,
             migrations, i18n, specs, dockerfiles, services, nb_src) -> dict:
    total_tests = sum(tests_par_cat.values())
    stack = langages_src.most_common(1)[0][0] if langages_src else "inconnue"
    stack_skill = {"Java": "java", "Kotlin": "java", "Scala": "java", "Groovy": "java",
                   "TypeScript": "js-ts", "JavaScript": "js-ts", "Vue": "js-ts", "Svelte": "js-ts",
                   "Python": "python"}.get(stack, "autres")
    nb_services = max(len(services), dockerfiles)
    reco = recommander(cibles, outils, infra, ci, signaux, tests_par_cat, total_tests, migrations, i18n,
                       specs, nb_src, nb_services, tests_instables)
    forme = forme_portefeuille(tests_par_cat, total_tests)
    modele, raison_modele = modele_suggere(cibles, nb_services, frameworks)
    profil, raison_profil = profil_suggere(nb_services, infra, signaux, cibles)
    return {
        "racine": str(racine),
        "stack_principale": stack, "fichier_stack": f"references/stacks/{stack_skill}.md",
        "langages_source": dict(langages_src.most_common(8)),
        "langages_tests": dict(langages_tests.most_common(5)),
        "fichiers_source": nb_src,
        "frameworks": sorted(frameworks),
        "cibles_suggerees": {k: sorted(v)[:5] for k, v in sorted(cibles.items())},
        "services_deployables_estimes": nb_services,
        "infrastructure": sorted(infra),
        "ci": {"systemes": sorted(ci["systemes"]), "lance_des_tests": ci["lance_tests"],
               "etapes_non_bloquantes": ci["non_bloquant"][:10], "fichiers": ci["fichiers"][:10]},
        "outils_de_test_et_qualite": sorted(outils),
        "tests_existants": {"total": total_tests, "par_niveau": dict(tests_par_cat.most_common()),
                            "exemples": {k: v for k, v in exemples_tests.items()},
                            "ratio_tests_sur_sources": round(total_tests / nb_src, 2) if nb_src else None,
                            "forme": forme},
        "alertes_tests": {"attentes_fixes_sleep": tests_instables, "tests_desactives": tests_desactives,
                          "fichiers_de_test_sans_assertion_visible": tests_sans_assertion},
        "signaux": {k: {"description": (SIGNAUX[k][1] if k in SIGNAUX else DESCRIPTIONS_EXTRA.get(k, k)),
                        "exemples": v} for k, v in sorted(signaux.items())},
        "migrations": sorted(migrations)[:5], "fichiers_i18n": sorted(i18n)[:5], "specs_interface": specs[:8],
        "modele_suggere": {"modele": modele, "raison": raison_modele},
        "profil_suggere": {"profil": profil, "raison": raison_profil},
        "types_recommandes": reco,
    }


DESCRIPTIONS_EXTRA = {
    "h2_en_test": "base en mémoire (H2/HSQLDB) dans les dépendances alors que la prod utilise un autre moteur",
    "ts_non_strict": "TypeScript sans \"strict\": true",
    "ui": "interface web (composants)",
}


def forme_portefeuille(cat: Counter, total: int) -> str:
    if total == 0:
        return "aucun test détecté"
    u, i, e = cat.get("unitaire", 0), cat.get("integration", 0), cat.get("e2e", 0)
    pu, pi, pe = (round(100 * x / total) for x in (u, i, e))
    desc = f"{pu} % unitaires, {pi} % intégration, {pe} % E2E"
    if e > u:
        return desc + " → cornet de glace (plus d'E2E que d'unitaires)"
    if i >= u and i > 0:
        return desc + " → forme trophée / nid d'abeilles"
    if u > 0 and i == 0 and e == 0:
        return desc + " → uniquement des unitaires (rien ne vérifie l'assemblage)"
    return desc + " → forme pyramide"


def modele_suggere(cibles, nb_services, frameworks):
    if nb_services >= 3 and "api" in cibles:
        return "nid-abeilles", f"{nb_services} services déployables estimés : le risque est dans les interactions"
    if "web" in cibles and ("Next.js" in frameworks or "React" in frameworks or "Vue" in frameworks
                            or "Angular" in frameworks or "Svelte" in frameworks):
        return "trophee", "front riche : socle statique + intégration composant/API simulée"
    if "embarque" in cibles:
        return "pyramide", "embarqué : pyramide stricte + SIL/PIL/HIL"
    if "bibliotheque" in cibles:
        return "pyramide", "bibliothèque/moteur : logique dense, peu d'I/O"
    return "pyramide", "application ou service unique : domaine en unitaire + étage d'intégration réaliste"


def profil_suggere(nb_services, infra, signaux, cibles):
    indices = []
    if "paiement" in signaux:
        indices.append("paiement (PCI DSS possible)")
    if any(k in cibles for k in ("embarque",)):
        indices.append("embarqué")
    if nb_services >= 3 or "Kubernetes" in infra:
        p = "scaleup"
        indices.insert(0, f"{nb_services} services / Kubernetes")
    else:
        p = "startup"
        indices.insert(0, "dépôt de taille modeste")
    if "llm" in signaux:
        indices.append("fonctionnalités IA")
    return p, "indices : " + ", ".join(indices) + " — à confirmer (réglementation, taille d'équipe)"


def recommander(cibles, outils, infra, ci, signaux, cat, total, migrations, i18n, specs, nb_src, nb_services,
                instables) -> list:
    recos: dict = {}
    ordre = {"P0": 0, "P1": 1, "P2": 2}

    def ajouter(type_, prio, raison, etat="à mettre en place", fichier=None):
        r = recos.setdefault(type_, {"type": type_, "priorite": prio, "etat": etat, "raisons": [],
                                     "reference": fichier or f"references/types/{FICHIER_TYPE[type_]}"})
        if ordre[prio] < ordre[r["priorite"]]:
            r["priorite"] = prio
        if etat != r["etat"]:
            r["etat"] = "partiel"
        if raison not in r["raisons"]:
            r["raisons"].append(raison)

    def ex(cle):
        return ", ".join(signaux.get(cle, [])[:3])

    has = outils.__contains__
    u, i, e = cat.get("unitaire", 0), cat.get("integration", 0), cat.get("e2e", 0)

    # Socle
    linters = {"ESLint", "Biome", "Ruff", "mypy", "pyright", "Checkstyle", "Error Prone", "SpotBugs", "PMD",
               "SonarQube", "Spotless", "TypeScript strict"}
    if not (linters & outils):
        ajouter("statique", "P0", "aucun linter, typage strict ni analyseur de bugs détecté")
    else:
        etat = "partiel" if ("ts_non_strict" in signaux or "SonarQube" not in outils) else "en place"
        ajouter("statique", "P1" if etat == "partiel" else "P2",
                f"présents : {', '.join(sorted(linters & outils))}" +
                (" ; TypeScript non strict" if "ts_non_strict" in signaux else "") +
                ("" if "SonarQube" in outils else " ; pas de porte qualité sur le nouveau code (SonarQube CaYC)"), etat)
    if nb_src:
        ratio = u / nb_src
        if u == 0:
            ajouter("unitaire", "P0", f"{nb_src} fichiers source et aucun test unitaire détecté")
        elif ratio < 0.2:
            ajouter("unitaire", "P0", f"{u} fichiers de tests unitaires pour {nb_src} fichiers source (ratio {ratio:.2f}) : "
                                      "couvrir d'abord le domaine et les règles", "partiel")
        else:
            ajouter("unitaire", "P2", f"{u} fichiers de tests unitaires (ratio {ratio:.2f}) : vérifier la force des assertions",
                    "en place")
    if not ci["systemes"]:
        ajouter("quality-gates", "P0", "aucune CI détectée : rien ne bloque une régression")
    elif not ci["lance_tests"]:
        ajouter("quality-gates", "P0", "la CI ne semble pas lancer les tests", "partiel")
    elif ci["non_bloquant"]:
        ajouter("quality-gates", "P0", "étapes CI non bloquantes : " + ", ".join(ci["non_bloquant"][:3]), "partiel")
    else:
        ajouter("quality-gates", "P2", "CI présente qui lance des tests : vérifier les étages et la protection de branche",
                "en place")

    # Données et dépendances
    if "h2_en_test" in signaux:
        ajouter("integration", "P0", f"base en mémoire en test alors que la prod utilise un autre moteur ({ex('h2_en_test')})"
                + (f" ; SQL spécifique : {ex('sql_specifique')}" if "sql_specifique" in signaux else ""))
    if "bdd_relationnelle" in signaux:
        etat = "en place" if has("Testcontainers") else ("partiel" if i else "à mettre en place")
        ajouter("integration", "P0" if etat != "en place" else "P2",
                f"accès base ({ex('bdd_relationnelle')})" + ("" if has("Testcontainers") else " sans Testcontainers"), etat)
    if "broker" in signaux:
        ajouter("integration", "P1", f"messages/événements ({ex('broker')}) : idempotence, désordre, DLQ avec le vrai broker")
        ajouter("contrats", "P1", f"schémas d'événements à faire évoluer sans casser les consommateurs ({ex('broker')})")
    if "http_sortant" in signaux:
        etat = "en place" if (has("WireMock") or has("MSW")) else "à mettre en place"
        ajouter("integration", "P1", f"appels HTTP sortants ({ex('http_sortant')}) : erreurs, timeouts, retries via WireMock/MSW", etat)
    if migrations:
        ajouter("migrations", "P1" if "Kubernetes" not in infra else "P0",
                f"migrations de schéma dans {', '.join(sorted(migrations)[:2])} : tester sur moteur réel + linter SQL"
                + ("" if has("Squawk") else " (aucun linter SQL détecté)"))
    if "donnees_perso" in signaux:
        ajouter("donnees", "P1", f"données personnelles dans le modèle ({ex('donnees_perso')}) : fixtures synthétiques, "
                                 "jamais de copie de production")

    # Interfaces
    if "api_exposee" in signaux:
        prio = "P0" if ("auth" in signaux or "multi_tenant" in signaux) else "P1"
        ajouter("api", prio, f"routes exposées ({ex('api_exposee')})" +
                (" avec authentification/multi-locataire : matrice d'autorisation et tests BOLA/BFLA" if prio == "P0" else ""),
                "partiel" if (has("REST Assured") or has("Supertest") or i) else "à mettre en place")
    if specs:
        ajouter("api", "P1", f"spec d'interface ({', '.join(specs[:2])}) : fuzzing de spec (Schemathesis)"
                + ("" if has("Schemathesis") else ", non détecté"))
    if nb_services >= 3 and ("http_sortant" in signaux or "broker" in signaux):
        ajouter("contrats", "P1", f"{nb_services} services déployables qui communiquent : contrats plutôt qu'E2E multi-services",
                "en place" if (has("Pact") or has("Spring Cloud Contract")) else "à mettre en place")
    if "mobile" in cibles and "api" in cibles:
        ajouter("contrats", "P1", "application mobile + API : les anciennes versions installées doivent rester compatibles")
    if "web" in cibles or "ui" in signaux:
        etat = "en place" if (has("Playwright") or has("Cypress") or has("Selenium") or e) else "à mettre en place"
        ajouter("e2e", "P1", "interface utilisateur : 5 à 10 parcours critiques en navigateur réel"
                + (f" ({e} fichiers E2E existants)" if e else ""), etat)
        ajouter("accessibilite", "P1", "interface publique : axe-core en CI + audit manuel (EAA/RGAA si service vendu dans l'UE)",
                "en place" if has("axe-core") else "à mettre en place")
        if has("Storybook"):
            ajouter("visuel", "P2", "Storybook présent : régression visuelle des composants",
                    "en place" if (has("Chromatic") or has("Percy") or has("Applitools")) else "à mettre en place")
    if e and u and e > u:
        ajouter("e2e", "P0", f"cornet de glace : {e} fichiers E2E pour {u} unitaires → descendre les règles d'un niveau", "partiel")
    if i18n:
        ajouter("i18n", "P1", f"ressources multilingues ({', '.join(sorted(i18n)[:2])}) : complétude des clés, pluriels, formats, pseudo-locale")
    if "temps" in signaux:
        ajouter("unitaire", "P1", f"horloge réelle lue directement ({ex('temps')}) : injecter Clock/horloge pour des tests déterministes")

    # Logique difficile
    if "calcul_monetaire" in signaux or "parsing" in signaux:
        src = ex("calcul_monetaire") or ex("parsing")
        ajouter("property-based", "P1", f"invariants naturels (montants, aller-retour de sérialisation) : {src}",
                "en place" if (has("jqwik") or has("fast-check") or has("Hypothesis") or cat.get("property-based")) else "à mettre en place")
    if u >= 20:
        ajouter("mutation", "P2", f"{u} fichiers unitaires : mesurer la force des assertions sur le domaine cœur",
                "en place" if (has("PITest") or has("StrykerJS/.NET") or has("mutmut")) else "à mettre en place")
    if "parsing" in signaux and any(k in signaux for k in ("api_exposee",)):
        ajouter("fuzzing", "P2", f"parsing/désérialisation d'entrées externes ({ex('parsing')})",
                "en place" if (has("Jazzer") or cat.get("fuzzing")) else "à mettre en place")
    if "concurrence" in signaux and nb_services >= 3:
        ajouter("formel", "P2", f"concurrence dans un système distribué ({ex('concurrence')}) : jcstress / TLA+ sur le composant critique")

    # Sécurité
    sast = {"Semgrep", "CodeQL", "SpotBugs"} & outils
    sca = {"OSV-Scanner", "Dependabot/Renovate", "Trivy", "OWASP Dependency-Check"} & outils
    secrets = {"gitleaks"} & outils
    if "api_exposee" in signaux or "web" in cibles or "auth" in signaux:
        manquants = [n for n, ok in (("SAST (Semgrep/CodeQL)", sast), ("SCA (OSV-Scanner/Dependabot)", sca),
                                     ("détection de secrets (gitleaks)", secrets)) if not ok]
        if manquants:
            ajouter("securite", "P0", "socle manquant : " + ", ".join(manquants),
                    "partiel" if (sast or sca or secrets) else "à mettre en place")
        else:
            ajouter("securite", "P2", "socle SAST/SCA/secrets présent : vérifier qu'il bloque en CI", "en place")
    if "paiement" in signaux:
        ajouter("securite", "P0", f"paiement ({ex('paiement')}) : PCI DSS 6.4.3/11.6.1 sur la page de paiement, pentest")

    # Charge, déploiement, production
    if "api_exposee" in signaux or "web" in cibles:
        ajouter("performance", "P1", "service exposé : smoke k6 en PR, charge au merge, soak/stress la nuit",
                "en place" if (has("k6") or has("Gatling") or has("JMeter") or has("Locust") or cat.get("perf")) else "à mettre en place")
    if {"Docker", "Kubernetes"} & infra:
        ajouter("deploiement", "P1", f"déploiement conteneurisé ({', '.join(sorted({'Docker', 'Kubernetes'} & infra))}) : "
                "smoke post-déploiement, rollback testé",
                "en place" if "Progressive delivery (Argo Rollouts/Flagger)" in infra else "à mettre en place")
    if "flags" in signaux:
        ajouter("deploiement", "P1", f"feature flags ({ex('flags')}) : tester les deux états et la panne du fournisseur")
    if "observabilite" not in signaux and ("api_exposee" in signaux or "web" in cibles):
        ajouter("observabilite", "P1", "aucune instrumentation détectée (OpenTelemetry, Micrometer, Sentry…) : "
                "prérequis du canary et du chaos")
    elif "observabilite" in signaux:
        ajouter("observabilite", "P2", f"instrumentation présente ({ex('observabilite')}) : SLO, alertes burn rate, sondes synthétiques",
                "partiel")
    if "resilience" in signaux:
        ajouter("chaos", "P1", f"retries/circuit breakers configurés ({ex('resilience')}) : les déclencher en test (ToxiProxy/WireMock)",
                "en place" if has("ToxiProxy") else "à mettre en place")
    elif nb_services >= 3:
        ajouter("chaos", "P2", f"{nb_services} services : pannes de dépendances et restauration de sauvegardes")
    if "bdd_relationnelle" in signaux:
        ajouter("chaos", "P2", "base de données en production : restauration de sauvegarde testée (3-2-1-1-0)")

    # IA
    if "llm" in signaux or "ia" in cibles:
        etat = "en place" if (has("DeepEval") or has("RAGAS") or has("Promptfoo")) else "à mettre en place"
        ajouter("eval-ia", "P0", f"appels LLM/RAG/agents ({ex('llm')}) : jeu d'évaluation, seuils en CI, red teaming", etat)

    # Instabilité
    if instables:
        ajouter("quality-gates", "P1", f"attentes fixes (sleep) dans les tests, source d'instabilité : {', '.join(instables[:3])}")

    liste = sorted(recos.values(), key=lambda r: (ordre[r["priorite"]], r["etat"] == "en place", r["type"]))
    return liste


FICHIER_TYPE = {
    "statique": "01-analyse-statique.md", "unitaire": "02-unitaire.md", "integration": "03-integration.md",
    "contrats": "04-contrats.md", "api": "05-api.md", "e2e": "06-e2e.md", "visuel": "07-regression-visuelle.md",
    "smoke": "08-smoke-sanity-regression-uat.md", "property-based": "09-property-based.md", "mutation": "10-mutation.md",
    "fuzzing": "11-fuzzing.md", "formel": "12-verification-formelle.md", "performance": "13-performance.md",
    "accessibilite": "14-accessibilite.md", "i18n": "15-i18n-l10n.md", "utilisabilite": "16-utilisabilite-exploratoire.md",
    "securite": "17-securite.md", "donnees": "18-donnees-de-test.md", "migrations": "19-migrations-bdd.md",
    "deploiement": "20-deploiement-progressif.md", "quality-gates": "21-quality-gates-ci.md",
    "observabilite": "22-observabilite-production.md", "chaos": "23-chaos-resilience.md", "ab": "24-ab-testing.md",
    "eval-ia": "25-eval-ia.md",
}


def afficher(r: dict) -> None:
    print(f"# Scan des tests — {r['racine']}\n")
    print(f"**Stack principale** : {r['stack_principale']} → {r['fichier_stack']}")
    print("**Langages (source)** : " + (", ".join(f"{k} ({v})" for k, v in r["langages_source"].items()) or "—"))
    print("**Frameworks** : " + (", ".join(r["frameworks"]) or "—"))
    print("**Infrastructure** : " + (", ".join(r["infrastructure"]) or "—"))
    print(f"**Services déployables estimés** : {r['services_deployables_estimes']}")
    print("\n## Cibles suggérées (--cible)")
    for c, raisons in r["cibles_suggerees"].items() or {"—": []}.items():
        print(f"- **{c}** : " + " ; ".join(raisons))
    t = r["tests_existants"]
    print(f"\n## Tests existants : {t['total']} fichiers (ratio tests/sources : {t['ratio_tests_sur_sources']})")
    for k, v in t["par_niveau"].items():
        exs = ", ".join(t["exemples"].get(k, [])[:2])
        print(f"- {k} : {v}" + (f" (ex. {exs})" if exs else ""))
    print(f"- **Forme** : {t['forme']}")
    print("\n## Outils de test et de qualité détectés")
    print(", ".join(r["outils_de_test_et_qualite"]) or "aucun")
    c = r["ci"]
    print(f"\n## CI : {', '.join(c['systemes']) or 'aucune'} · lance des tests : {'oui' if c['lance_des_tests'] else 'non'}")
    for x in c["etapes_non_bloquantes"]:
        print(f"- étape non bloquante : {x}")
    a = r["alertes_tests"]
    if any(a.values()):
        print("\n## Alertes sur les tests (à confirmer)")
        for x in a["attentes_fixes_sleep"]:
            print(f"- attente fixe : {x}")
        for x in a["tests_desactives"]:
            print(f"- test désactivé : {x}")
        for x in a["fichiers_de_test_sans_assertion_visible"]:
            print(f"- aucune assertion visible : {x}")
    print("\n## Signaux dans le code (à confirmer en lisant les fichiers)")
    for k, v in r["signaux"].items():
        print(f"- **{k}** — {v['description']} : {', '.join(v['exemples'])}")
    if r["migrations"]:
        print(f"- **migrations** : {', '.join(r['migrations'])}")
    if r["fichiers_i18n"]:
        print(f"- **i18n** : {', '.join(r['fichiers_i18n'])}")
    if r["specs_interface"]:
        print(f"- **specs d'interface** : {', '.join(r['specs_interface'])}")
    m, p = r["modele_suggere"], r["profil_suggere"]
    print(f"\n## Modèle suggéré : {m['modele']} — {m['raison']}")
    print(f"## Profil suggéré : {p['profil']} — {p['raison']}")
    print("\n## Types de tests recommandés (avant tri final par strategie/selection.md)")
    print("| Prio | Type | État | Pourquoi | Référence |\n|---|---|---|---|---|")
    for x in r["types_recommandes"]:
        print(f"| {x['priorite']} | {x['type']} | {x['etat']} | {' ; '.join(x['raisons'])} | {x['reference']} |")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("racine", nargs="?", default=".")
    ap.add_argument("--perimetre", help="sous-dossier à analyser (module, service)")
    ap.add_argument("--json", action="store_true", help="sortie JSON")
    a = ap.parse_args()
    racine = Path(a.racine).resolve()
    if a.perimetre:
        racine = (racine / a.perimetre).resolve()
    if not racine.is_dir():
        print(f"Dossier introuvable : {racine}", file=sys.stderr)
        return 2
    r = analyser(racine)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        afficher(r)
    return 0


if __name__ == "__main__":
    sys.exit(main())
