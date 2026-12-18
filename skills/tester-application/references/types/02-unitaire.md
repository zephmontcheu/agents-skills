# Tests unitaires et de composants (`--type unitaire`)

> Vérifier une unité de logique (fonction, classe, composant) isolée de l'I/O, de façon rapide et déterministe. C'est la base de la pyramide et le premier filet de sécurité de toute logique métier.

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

- **Prouve** : qu'une règle, un calcul, une transformation, une machine à états ou un composant UI se comporte comme attendu pour des entrées données, y compris aux limites et en erreur.
- **Ne prouve pas** : que les unités fonctionnent ensemble, que le SQL est valide, que la sérialisation réseau est correcte, ni que les doublures (mocks) reflètent le vrai comportement des dépendances.

## 2. Quand l'utiliser — signaux

- Classes de domaine, services, calculateurs, validateurs, mappers, parseurs, utilitaires.
- Conditions nombreuses (`if/else`, `switch`, règles combinées), arithmétique monétaire (`BigDecimal`, arrondis), dates et fuseaux, statuts.
- Composants UI avec logique d'affichage (états vide/erreur/chargement, formatage).
- Chaque bug corrigé (test de non-régression au plus bas niveau).

## 3. Pourquoi

- Feedback en secondes, localisation précise du défaut, coût CI minimal (~50 tests unitaires pour le temps d'un test E2E de 3 s).
- ~80 % des défauts se concentrent dans ~20 % des modules : couvrir densément le domaine cœur rapporte le plus.
- Base du TDD (baisse des défauts externes mesurée jusqu'à −40 % chez IBM).

## 4. Outils par stack

| Stack | Runner | Assertions | Doublures | Divers |
|---|---|---|---|---|
| Java / Kotlin | JUnit Jupiter (JUnit 5, JUnit 6 depuis 2025) | AssertJ | Mockito (Kotlin : MockK) | `@ParameterizedTest`, `Clock` injectable, Awaitility pour l'asynchrone |
| Spring | tests sans contexte d'abord ; slices `@WebMvcTest`, `@JsonTest` si nécessaire | AssertJ, JsonPath | `@MockitoBean` | éviter `@SpringBootTest` pour de l'unitaire |
| JS / TS | Vitest (nouveaux projets), Jest (existant stable) | expect intégré | `vi.fn`, `vi.useFakeTimers` | Testing Library pour les composants |
| Python | pytest | `assert` natif | `unittest.mock`, pytest-mock | `freezegun`/`time-machine`, `pytest.mark.parametrize` |
| Go | `go test` | testify (optionnel) | interfaces + fakes | tests par table |
| Rust | `cargo test` | `assert_eq!` | traits + fakes, mockall | `#[cfg(test)]` |
| .NET | xUnit / NUnit | FluentAssertions ou Shouldly | NSubstitute, Moq | `TimeProvider` |
| Flutter / Dart | `flutter_test` | `expect` | mocktail | widget tests |

## 5. Procédure d'implémentation par un agent

1. **Choisir l'unité** : comportement observable d'un module (entrée → sortie, ou commande → état/événement), pas une méthode privée.
2. **Lister les cas** avec `strategie/conception-et-methodes.md` §8 : classes d'équivalence, valeurs limites, table de décision, transitions interdites, erreurs typiques.
3. **Rendre testable si nécessaire**, sans changer le comportement : injecter l'horloge (`Clock`), l'aléa, les identifiants ; extraire une fonction pure. Signaler toute modification du code de production.
4. **Doublures avec parcimonie** : remplacer seulement les frontières (I/O, réseau, horloge). Préférer un *fake* en mémoire à un mock qui vérifie des appels. Ne jamais mocker le type que l'on teste ni les objets valeur.
5. **Écrire** avec la structure Arrange / Act / Assert, un comportement par test, un nom qui décrit le comportement.
6. **Voir rouge** : casser volontairement la règle (inverser une comparaison) et vérifier qu'au moins un test échoue ; restaurer.
7. **Lancer 3 fois** et en ordre aléatoire si le runner le permet (JUnit `MethodOrderer.Random`, `pytest -p randomly`).

## 6. Exemples

Java — JUnit 5 + AssertJ, tests paramétrés et valeurs limites :

```java
class RemiseCalculatorTest {
    private final RemiseCalculator calculator = new RemiseCalculator();

    @ParameterizedTest(name = "premium={0}, panier={1} → remise {2}")
    @CsvSource({
        "true,  120.00, 18.00",
        "true,  100.00,  5.00",   // limite : 100 n'est pas > 100
        "true,  100.01, 15.00",
        "false, 120.00,  6.00",
        "false,  99.99,  0.00"
    })
    void applique_la_bonne_remise(boolean premium, BigDecimal panier, BigDecimal attendue) {
        assertThat(calculator.remise(premium, panier)).isEqualByComparingTo(attendue);
    }

    @Test
    void refuse_un_panier_negatif() {
        assertThatThrownBy(() -> calculator.remise(true, new BigDecimal("-1")))
            .isInstanceOf(IllegalArgumentException.class)
            .hasMessageContaining("panier");
    }
}
```

Java — horloge injectée au lieu de `LocalDate.now()` :

```java
class AbonnementTest {
    @Test
    void expire_le_lendemain_de_la_date_de_fin() {
        var horloge = Clock.fixed(Instant.parse("2026-03-01T00:00:00Z"), ZoneOffset.UTC);
        var abonnement = new Abonnement(LocalDate.parse("2026-02-28"), horloge);
        assertThat(abonnement.estExpire()).isTrue();
    }
}
```

TypeScript — Vitest + Testing Library :

```ts
it("affiche un message quand la liste est vide", () => {
  render(<ListeCommandes commandes={[]} />);
  expect(screen.getByRole("status")).toHaveTextContent("Aucune commande");
});
```

Python — pytest paramétré :

```python
@pytest.mark.parametrize("montant, attendu", [(0, "0,00 €"), (1234.5, "1 234,50 €"), (-3, "-3,00 €")])
def test_formate_les_montants(montant, attendu):
    assert formater_euros(montant) == attendu
```

## 7. Intégration CI

- À chaque push et PR, **bloquant**. Doit rester sous quelques minutes.
- Couverture mesurée (JaCoCo, c8/v8, coverage.py) ; porte sur le **nouveau** code (≥ 80 %), pas sur le total.
- Java/Maven : unitaires par Surefire (`*Test`), intégration par Failsafe (`*IT`) pour séparer les étages.

## 8. Définition de « fini »

- Cas nominaux, limites et erreurs couverts pour chaque règle visée.
- Chaque test a été vu rouge au moins une fois.
- Aucun accès réseau, disque ou horloge réelle ; ordre d'exécution indifférent.
- Suite unitaire complète < 2 à 3 minutes (sinon, chercher ce qui n'est pas unitaire).

## 9. Pièges

- **Sur-mock** : tester que `repository.save()` a été appelé au lieu de tester le résultat ; tous les composants sont verts isolément et cassés ensemble.
- Tests couplés à l'implémentation (méthodes privées, ordre des appels) qui cassent à chaque refactoring → envisager le modèle diamant.
- Assertions faibles (`assertNotNull`) : la couverture monte, la détection non (vérifier par mutation).
- `@SpringBootTest` pour tester une classe sans dépendance : lent et inutile.
- Snapshots géants acceptés sans lecture.

## 10. Dosage par profil

- **Startup** : domaine cœur et chaque bug corrigé ; pas de cible de couverture globale.
- **Scale-up** : + porte de couverture sur le nouveau code, mutation sur le cœur.
- **Régulé** : + couverture structurelle exigée (branches, MC/DC selon criticité), traçabilité exigence → test.
