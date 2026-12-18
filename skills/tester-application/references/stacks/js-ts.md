# Stack JavaScript / TypeScript (Node, React, Vue, Angular, Next.js, NestJS)

> Outils, conventions et commandes pour implémenter chaque type de test dans un projet JS/TS.

## 1. Détecter la stack et ses conventions

- `package.json` (scripts `test`, `test:e2e`), gestionnaire (`package-lock.json`, `pnpm-lock.yaml`, `yarn.lock`, `bun.lockb`), monorepo (Nx, Turborepo, workspaces).
- Runner existant : `vitest.config.*`, `jest.config.*`, `playwright.config.*`, `cypress.config.*`, `.mocharc`.
- Conventions : `*.test.ts`, `*.spec.ts`, `__tests__/`, `e2e/`, `tests/`.
- `tsconfig.json` : `strict` activé ? `noUncheckedIndexedAccess` ?

## 2. Outils par type de test

| Type | Outils |
|---|---|
| `statique` | `tsc --noEmit` (strict), ESLint + typescript-eslint (`strict-type-checked`), Biome, Prettier, dependency-cruiser (architecture), eslint-plugin-i18next |
| `unitaire` | **Vitest** (nouveaux projets ; ESM et TS natifs, 2–4× plus rapide que Jest selon des bancs d'essai), Jest (suites existantes stables), Testing Library (React/Vue/Angular/Svelte), `vi.useFakeTimers` |
| `integration` | Testing Library + **MSW**, Supertest (API Node), testcontainers-node, Vitest projets séparés |
| `contrats` | Pact JS, BDCT, Specmatic |
| `api` | Supertest, Playwright `request`, Bruno / Newman, Schemathesis (CLI) |
| `e2e` | **Playwright Test** (multi-moteurs, auto-attente, sharding, Trace Viewer), Cypress (existant) |
| `visuel` | `toHaveScreenshot` (Playwright), Storybook + Chromatic, Percy, Applitools, Argos |
| `property-based` | **fast-check** |
| `mutation` | **StrykerJS** (runner Vitest/Jest, incrémental) |
| `fuzzing` | Jazzer.js, Schemathesis pour les API |
| `performance` | **k6** (scripts JS/TS), Artillery, autocannon (micro), Vitest bench, Lighthouse CI (front) |
| `accessibilite` | `@axe-core/playwright`, `vitest-axe` / `jest-axe`, Storybook a11y, Pa11y CI, Lighthouse |
| `i18n` | `Intl`, FormatJS, i18next, pseudo-locale, Playwright `locale` / `timezoneId` |
| `securite` | `npm audit` / `pnpm audit`, OSV-Scanner, Semgrep, CodeQL, gitleaks, Socket (supply chain), `@cyclonedx/cyclonedx-npm` |
| `donnees` | @faker-js/faker, fishery |
| `migrations` | Prisma Migrate, Knex, Drizzle + Testcontainers, Squawk |
| `observabilite` | OpenTelemetry JS, Sentry, Grafana Faro, `web-vitals` |
| `eval-ia` | Promptfoo, DeepEval (via Python) ou évaluateurs JS (Vercel AI SDK evals, LangSmith JS) |

## 3. Organisation recommandée

- Vitest **workspace / projects** : `unit` (environnement node ou jsdom/happy-dom, rapide) et `integration` (MSW, conteneurs) séparés.
- Playwright : `tests/e2e`, projets par navigateur, `storageState` pour l'authentification, `webServer` pour démarrer l'application.
- Monorepo : `nx affected -t test` ou filtres Turborepo pour la sélection par impact.

## 4. Commandes utiles

```bash
npx vitest run                         # unitaires (une fois)
npx vitest run --project integration
npx vitest --coverage
npx playwright test --project=chromium
npx playwright test --grep @smoke
npx playwright test path/test.spec.ts --repeat-each=20   # stabilité
npx playwright show-trace trace.zip
npx stryker run --incremental
k6 run perf/smoke.js
```

## 5. Pièges

- `jsdom` qui ne reproduit pas le navigateur (layout, CSS) : ces vérifications vont en Playwright.
- Mocker `fetch` à la main au lieu de MSW (le vrai client n'est pas exercé).
- Snapshots de composants géants acceptés sans lecture.
- Sélecteurs CSS dans les E2E au lieu de rôles accessibles.
- `setTimeout` réels dans les tests ; promesses non attendues (tests verts qui ne vérifient rien) → règle ESLint `@typescript-eslint/no-floating-promises`.
- Migrer Jest → Vitest sans problème de lenteur mesuré.
