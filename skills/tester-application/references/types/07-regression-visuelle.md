# Tests de régression visuelle (`--type visuel`)

> Comparer des captures d'écran à des références approuvées pour détecter les défauts de rendu (CSS cassé, chevauchements, éléments masqués) que les assertions sur le DOM ne voient pas.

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

- **Prouve** : qu'un écran ou composant s'affiche comme la référence approuvée, au pixel près ou à une tolérance près, pour un navigateur, une taille d'écran et un thème donnés.
- **Ne prouve pas** : que le comportement est correct, ni que le rendu est accessible ; une référence fausse approuvée par erreur devient la vérité.

## 2. Quand l'utiliser — signaux

- Design system, bibliothèque de composants (Storybook), thèmes clair/sombre, plusieurs tailles d'écran.
- Refactorings CSS fréquents (migration Tailwind, mise à jour de framework UI).
- Incidents « la page s'affichait mal sur mobile » sans erreur fonctionnelle.
- Pages marketing ou de paiement où l'apparence engage la confiance.

## 3. Pourquoi

- Des chevauchements, rendus brisés ou textes coupés sont invisibles au DOM : le test fonctionnel passe, l'utilisateur voit une page cassée.
- Une capture par composant dans Storybook coûte bien moins cher qu'un E2E et couvre toutes les variantes.
- **Applitools** filtre le bruit de rendu par Visual AI ; **Chromatic** s'intègre à Storybook ; **Percy**, **Argos CI**, **Vizzly** et les captures natives de Playwright couvrent le reste.

## 4. Outils par stack

| Contexte | Outils |
|---|---|
| Web, Playwright déjà présent | `expect(page).toHaveScreenshot()` (natif, références dans Git) |
| Storybook | Chromatic, test-runner Storybook + Playwright |
| Service géré multi-navigateurs | Percy, Applitools (Visual AI), Argos CI, Vizzly |
| Android | Paparazzi, Roborazzi (Compose), screenshot tests |
| iOS | swift-snapshot-testing |
| Flutter | golden tests (`matchesGoldenFile`) |
| Java (Selenium/Playwright Java) | captures Playwright Java + comparaison par service (Applitools, Percy) |

## 5. Procédure d'implémentation par un agent

1. Choisir le périmètre : composants du design system d'abord (variantes, états), puis 3 à 5 pages clés.
2. **Stabiliser le rendu** : polices embarquées, animations désactivées (`animations: 'disabled'`), date et données figées, masquage des zones dynamiques (horodatages, avatars, publicités), viewport fixe.
3. **Générer les références dans le même environnement que la CI** (image Docker identique) : une référence produite sur macOS échouera sous Linux.
4. Définir une tolérance raisonnable (`maxDiffPixelRatio`) plutôt que zéro.
5. Organiser la revue : toute mise à jour de référence passe par la PR, avec le diff visuel sous les yeux du relecteur.
6. Voir rouge : modifier une marge ou une couleur → la comparaison échoue.

## 6. Exemples

Playwright :

```ts
test("la page tarifs reste stable", async ({ page }) => {
  await page.goto("/tarifs");
  await expect(page).toHaveScreenshot("tarifs.png", {
    fullPage: true,
    animations: "disabled",
    mask: [page.getByTestId("horodatage")],
    maxDiffPixelRatio: 0.01,
  });
});
```

Mise à jour des références (dans le conteneur CI) :

```bash
docker run --rm -v "$PWD":/work -w /work mcr.microsoft.com/playwright:<version> \
  npx playwright test --update-snapshots tests/visuel
```

## 7. Intégration CI

- Composants : à chaque PR touchant l'UI (filtrage par chemins), non bloquant au début puis bloquant une fois stable.
- Pages : au merge ou la nuit, multi-navigateurs.
- Les diffs sont publiés comme artefacts ou dans l'interface du service.

## 8. Définition de « fini »

- Références générées dans l'environnement CI, versionnées ou stockées par le service.
- Zones dynamiques masquées ; 10 exécutions sans faux positif.
- Processus de revue des mises à jour en place.

## 9. Pièges

- Références approuvées en masse sans regarder (« update all »).
- Polices système différentes entre local et CI.
- Captures pleine page de contenus éditoriaux qui changent chaque semaine.

## 10. Dosage par profil

- **Startup** : optionnel ; captures Playwright natives sur 3 pages si le front est le produit.
- **Scale-up** : design system couvert (Chromatic/Percy/Applitools).
- **Régulé** : selon exigences d'interface (documents générés, écrans réglementaires).
