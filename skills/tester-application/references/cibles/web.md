# Cible `web` — SPA, sites, SaaS côté navigateur

> Applications rendues dans le navigateur : SPA (React, Vue, Angular, Svelte), rendu serveur (Next.js, Nuxt, Thymeleaf, Django templates), SaaS multi-locataire. Presque toujours associée à la cible `api`.

## 1. Où se trouvent les risques

- Parcours de revenu et d'activation (inscription, connexion, paiement, action cœur).
- État client complexe (formulaires multi-étapes, caches, optimistic UI).
- Compatibilité navigateurs (WebKit/Safari en particulier), tailles d'écran.
- Accessibilité (obligation EAA/RGAA), rendu visuel, internationalisation.
- Scripts tiers sur les pages sensibles (paiement : PCI DSS 6.4.3 / 11.6.1), en-têtes de sécurité.
- Performance perçue (Core Web Vitals).

## 2. Modèle de portefeuille recommandé

**Testing Trophy** : socle d'analyse statique (TypeScript strict, ESLint), beaucoup de tests de composants et d'intégration (composant + API simulée par MSW), quelques E2E Playwright sur les parcours critiques.

## 3. Types par ordre de priorité habituel

| Prio | Type | Pourquoi pour le web |
|---|---|---|
| P0 | `statique` | TypeScript strict et lint éliminent une classe entière de bugs |
| P0 | `unitaire` (composants, hooks, utilitaires) | logique d'affichage, formatage, états vide/erreur/chargement |
| P0 | `integration` (Testing Library + MSW) | composant réel + réponses réseau simulées : meilleur ratio confiance/coût |
| P1 | `e2e` (5–10 parcours Playwright, Chromium + WebKit) | preuve que les parcours fonctionnent assemblés |
| P1 | `accessibilite` (axe-core dans les tests de composants et les E2E) | obligation légale, six erreurs fréquentes évitables |
| P1 | `securite` (en-têtes, CSP, cookies, scripts tiers) | A02 Security Misconfiguration |
| P2 | `visuel` | si design system ou front = produit |
| P2 | `i18n` | si plusieurs langues ou marchés |
| P2 | `observabilite` (RUM, Core Web Vitals, erreurs JS) | ce que vivent réellement les utilisateurs |
| P2 | `ab` | si trafic suffisant |

## 4. Points spécifiques

- **Localisateurs** par rôle et nom accessible : ils servent à la fois la stabilité des tests et l'accessibilité.
- **MSW** partagé entre tests de composants, Storybook et développement local : une seule source de réponses simulées, alignée sur la spec OpenAPI.
- **Rendu serveur / hydratation** : tester au moins un parcours avec JavaScript lent ou désactivé si le SEO ou la robustesse comptent.
- **Matrice navigateurs** : Chromium en PR, WebKit et Firefox au merge ; appareils mobiles émulés pour les mises en page responsive, appareils réels si la cible est surtout mobile.
- **Page de paiement** : sonde qui inventorie scripts et en-têtes reçus par le navigateur et alerte sur toute modification (PCI DSS).

## 5. Outils par défaut

Vitest (ou Jest existant) + Testing Library + MSW ; Playwright Test (+ `@axe-core/playwright`) ; Storybook + Chromatic ou captures Playwright ; Lighthouse CI ; RUM (Sentry, Grafana Faro).
