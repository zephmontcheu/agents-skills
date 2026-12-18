# Tests d'accessibilité numérique (`--type accessibilite`)

> Vérifier que l'application est utilisable par les personnes handicapées (clavier seul, lecteurs d'écran, basse vision, troubles cognitifs) et conforme à WCAG 2.2 AA, RGAA et EN 301 549. Obligation légale pour de nombreux services depuis juin 2025.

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

- **Prouve (automatisé)** : l'absence des défauts détectables par machine : contrastes, textes alternatifs manquants, champs sans label, liens et boutons vides, langue du document, rôles ARIA invalides.
- **Ne prouve pas** : la conformité. Les scanners ne détectent en général que **30 à 40 %** des non-conformités WCAG (axe-core revendique ~57 % sur son propre périmètre). Sur les 9 nouveaux critères de WCAG 2.2, seul 2.5.8 (taille de cible) est automatisable de façon fiable d'après Deque ; Focus Appearance, Focus Not Obscured, Dragging Movements et Accessible Authentication demandent une revue humaine.

## 2. Quand l'utiliser — signaux

- Interface publique vendue dans l'UE (e-commerce, banque, transport, télécoms, livres numériques) → EAA.
- Service public ou administration française → RGAA et déclaration d'accessibilité.
- Composants UI maison (menus, modales, carrousels, sélecteurs de dates, drag and drop).
- Formulaires (inscription, paiement), authentification (captcha, codes).

## 3. Pourquoi

- **Obligation** : European Accessibility Act applicable depuis le 28 juin 2025 ; RGAA (106 critères, déclaration publique : conforme 100 %, partiellement ≥ 50 %, non conforme < 50 %) ; EN 301 549 v4.1.1 alignée sur WCAG 2.2 AA. Voir `conformite.md` §1.
- L'automatisation prévient les six erreurs les plus fréquentes à coût quasi nul ; l'audit manuel trouve le reste.

## 4. Outils par stack

| Besoin | Outils |
|---|---|
| Moteur de règles | axe-core (Deque) — motorise aussi Lighthouse, Accessibility Insights, Pa11y 9.1 |
| Dans les tests E2E | `@axe-core/playwright`, `cypress-axe`, axe-core-maven-html / `axe-core-selenium` (Java), `axe-playwright-python` |
| Dans les tests de composants | `vitest-axe` / `jest-axe`, Storybook a11y addon |
| Pages entières en CI | Pa11y CI, Lighthouse CI |
| Audit visuel | WAVE |
| Mobile | Accessibility Scanner (Android), Accessibility Inspector (Xcode), Espresso `AccessibilityChecks` |
| Audit manuel | clavier seul ; NVDA, JAWS (Windows), VoiceOver (macOS/iOS), TalkBack (Android) ; zoom 200–400 % ; grille RGAA |

## 5. Procédure d'implémentation par un agent

1. **Automatiser** : ajouter un contrôle axe-core sur chaque page des parcours E2E et sur les composants du design system (niveau WCAG 2.2 AA : tags `wcag2a`, `wcag2aa`, `wcag21aa`, `wcag22aa`).
2. **Corriger le code** en priorité sur les six erreurs fréquentes : contrastes, `alt`, labels, liens/boutons vides, `lang`, structure de titres.
3. **Tests clavier automatisés** sur les composants interactifs : ordre de tabulation, focus visible, piège de focus dans les modales, fermeture par Échap.
4. **Préparer l'audit manuel** (ce qu'un agent ne peut pas faire seul) : liste des pages représentatives, grille RGAA ou WCAG, scénarios lecteur d'écran ; recommander un auditeur humain pour la conformité déclarée.
5. Ne pas « corriger » une alerte par un `aria-hidden` ou un rôle ARIA injustifié : préférer le HTML sémantique.

## 6. Exemples

Playwright + axe-core :

```ts
import AxeBuilder from "@axe-core/playwright";

test("la page de paiement n'a pas de violation WCAG 2.2 AA détectable", async ({ page }) => {
  await page.goto("/paiement");
  const resultats = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"])
    .analyze();
  expect(resultats.violations).toEqual([]);
});

test("la modale se ferme avec Échap et rend le focus", async ({ page }) => {
  await page.goto("/compte");
  const bouton = page.getByRole("button", { name: "Supprimer le compte" });
  await bouton.click();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toBeHidden();
  await expect(bouton).toBeFocused();
});
```

Java — Selenium + axe-core :

```java
@Test
void accueil_sans_violation_axe() {
    driver.get(baseUrl + "/");
    Results r = new AxeBuilder().withTags(List.of("wcag2a", "wcag2aa", "wcag22aa")).analyze(driver);
    assertThat(r.getViolations()).isEmpty();
}
```

Composant (Vitest) :

```ts
import { axe } from "vitest-axe";
it("le formulaire d'inscription est accessible", async () => {
  const { container } = render(<FormulaireInscription />);
  expect(await axe(container)).toHaveNoViolations();
});
```

## 7. Intégration CI

- Composants et pages des parcours : axe-core à chaque PR, **bloquant** sur les nouvelles violations (geler l'existant dans une liste d'exceptions datée).
- Pa11y CI / Lighthouse CI sur un échantillon de pages au merge.
- Audit manuel : à chaque refonte majeure et au moins annuel pour une déclaration de conformité.

## 8. Définition de « fini »

- axe-core intégré aux tests de composants et aux E2E ; zéro nouvelle violation acceptée.
- Composants interactifs testés au clavier.
- Plan d'audit manuel et déclaration d'accessibilité à jour (si obligation).

## 9. Pièges

- Croire qu'un score Lighthouse de 100 signifie « conforme ».
- Ajouter des attributs ARIA partout (« no ARIA is better than bad ARIA »).
- Désactiver les règles qui gênent.
- Captcha visuel ou authentification par mémorisation (critère WCAG 2.2 Accessible Authentication).

## 10. Dosage par profil

- **Startup** : axe-core en CI sur les parcours et composants ; correction des six erreurs fréquentes.
- **Scale-up** : + tests clavier des composants, audit manuel des parcours clés.
- **Régulé / public** : + audit complet RGAA ou EN 301 549, déclaration publique, plan pluriannuel.
