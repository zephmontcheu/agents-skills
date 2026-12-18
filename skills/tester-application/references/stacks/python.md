# Stack Python (Django, FastAPI, Flask, data, IA)

> Outils, conventions et commandes pour implémenter chaque type de test dans un projet Python.

## 1. Détecter la stack et ses conventions

- `pyproject.toml` (Poetry, uv, Hatch, PDM), `requirements*.txt`, `setup.cfg`, `tox.ini`, `noxfile.py`.
- Runner : pytest (quasi universel), unittest (ancien), Django test runner.
- Conventions : `tests/`, `test_*.py`, `*_test.py`, `conftest.py` (fixtures), marqueurs déclarés dans `pyproject.toml`.

## 2. Outils par type de test

| Type | Outils |
|---|---|
| `statique` | **Ruff** (lint + format), **mypy --strict** ou pyright, Bandit (sécurité), import-linter (architecture) |
| `unitaire` | **pytest**, `pytest.mark.parametrize`, pytest-mock / `unittest.mock`, freezegun / time-machine, pytest-randomly (ordre aléatoire) |
| `integration` | testcontainers-python, pytest-django (`django_db`), FastAPI `TestClient` / httpx `AsyncClient`, **respx** / responses (HTTP simulé), pytest-asyncio |
| `contrats` | pact-python, Schemathesis |
| `api` | httpx + pytest, **Schemathesis** (bibliothèque pytest ou CLI) |
| `e2e` | pytest-playwright, Selenium |
| `property-based` | **Hypothesis** (+ `hypothesis.stateful` pour les machines à états) |
| `mutation` | **mutmut**, cosmic-ray |
| `fuzzing` | **Atheris**, Hypothesis |
| `performance` | **Locust**, k6 (externe), pytest-benchmark, py-spy (profilage) |
| `accessibilite` | axe-playwright-python, Pa11y (CLI) |
| `i18n` | Babel, gettext, contrôles de catalogues `.po` |
| `securite` | Bandit, Semgrep, **pip-audit**, OSV-Scanner, Safety, gitleaks, cyclonedx-py |
| `donnees` | Faker, **factory_boy**, Polyfactory (Pydantic), SDV (synthétique statistique) |
| `migrations` | Alembic (+ `alembic check`), Django migrations (+ django-migration-linter), Squawk |
| `observabilite` | OpenTelemetry Python, Sentry, Pyroscope |
| `eval-ia` | **DeepEval** (syntaxe pytest), **RAGAS**, Promptfoo (CLI), Arize Phoenix, Langfuse |

## 3. Organisation recommandée

```toml
[tool.pytest.ini_options]
addopts = "-ra --strict-markers"
markers = ["integration: nécessite Docker", "e2e: navigateur", "smoke: vérification rapide", "slow"]
```

- Unitaires par défaut ; `pytest -m "not integration and not e2e"` en pré-commit.
- Fixtures de conteneurs avec `scope="session"` pour la vitesse ; isolation des données par transaction annulée.
- `pytest-xdist` (`-n auto`) pour paralléliser une fois les tests isolés.

## 4. Commandes utiles

```bash
pytest -m "not integration"
pytest -m integration
pytest -n auto --cov=src --cov-branch --cov-report=xml
pytest --count=20 tests/test_x.py::test_y      # stabilité (pytest-repeat)
mutmut run --paths-to-mutate src/domaine
schemathesis run http://localhost:8000/openapi.json --checks all
locust -f perf/locustfile.py --headless -u 200 -r 20 -t 15m
pip-audit
```

## 5. Pièges

- Fixtures avec état partagé entre tests (scope trop large pour des données mutables).
- SQLite en test pour une prod PostgreSQL.
- `time.sleep` dans les tests ; horloge non figée.
- Tests asynchrones mal configurés (boucle d'événements partagée, `pytest-asyncio` en mode strict).
- Mocks `patch` sur le mauvais chemin d'import (patcher là où l'objet est utilisé, pas là où il est défini).
