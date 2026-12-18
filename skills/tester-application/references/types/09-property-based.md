# Property-based testing (`--type property-based`)

> Remplacer des exemples figés par des **invariants** (propriétés vraies pour toutes les entrées) que le framework vérifie sur des centaines d'entrées générées, puis réduit (shrinking) au plus petit contre-exemple.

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

- **Prouve** : qu'une propriété tient sur un large échantillon d'entrées, y compris des cas limites auxquels personne n'avait pensé (chaînes vides, Unicode, valeurs extrêmes, listes énormes, doublons).
- **Ne prouve pas** : que la propriété tient pour **toutes** les entrées (c'est le rôle de la vérification formelle), ni que la propriété choisie est la bonne.

## 2. Quand l'utiliser — signaux

- Paires inverses : `serialize`/`deserialize`, `encode`/`decode`, `parse`/`format`, `compress`/`decompress`, mappers DTO ↔ entité.
- Fonctions avec invariants : tri, fusion, déduplication, normalisation, calcul monétaire (somme des parts = total), conversion de devises, pagination.
- Opérations idempotentes (`normaliser(normaliser(x)) == normaliser(x)`).
- Machines à états, structures de données maison, algorithmes optimisés comparables à une version simple (oracle).

## 3. Pourquoi

- Un humain écrit 5 exemples ; le générateur en essaie des centaines et trouve les cas limites.
- Le shrinking donne un contre-exemple minimal, immédiatement compréhensible.
- Combine bien avec les tests d'API : Schemathesis est du PBT appliqué aux specs OpenAPI.

## 4. Outils par stack

| Stack | Outil |
|---|---|
| Java | jqwik (moteur JUnit 5) ; junit-quickcheck (ancien) |
| Kotlin | Kotest property testing |
| JS / TS | fast-check (s'intègre à Vitest/Jest) |
| Python | Hypothesis (+ `hypothesis.stateful` pour les machines à états) |
| Go | `testing/quick`, rapid, gopter |
| Rust | proptest, quickcheck |
| .NET | FsCheck, CsCheck |
| Haskell / Erlang | QuickCheck, PropEr (historiques) |

## 5. Procédure d'implémentation par un agent

1. Repérer les fonctions candidates (signaux §2).
2. Choisir une famille de propriétés :
   - **aller-retour** : `decode(encode(x)) == x` ;
   - **invariant** : la sortie triée a la même taille et les mêmes éléments, et chaque élément ≤ le suivant ;
   - **idempotence** : `f(f(x)) == f(x)` ;
   - **oracle** : la version optimisée donne le même résultat que la version naïve ;
   - **conservation** : la somme des parts répartie == le total (centimes compris) ;
   - **commutativité / associativité** quand elles doivent tenir.
3. Écrire des **générateurs** réalistes (contraintes du domaine : montants ≥ 0 à 2 décimales, emails valides) et d'autres hostiles (Unicode, extrêmes).
4. Fixer la graine en CI et la journaliser pour rejouer un échec ; transformer chaque contre-exemple trouvé en test d'exemple permanent.
5. Voir rouge : introduire un arrondi fautif → la propriété doit trouver un contre-exemple.

## 6. Exemples

Java — jqwik, répartition d'un montant sans perte de centime :

```java
class RepartitionProperties {

    @Property
    void la_somme_des_parts_egale_le_total(
            @ForAll @BigRange(min = "0.00", max = "1000000.00") @Scale(2) BigDecimal total,
            @ForAll @IntRange(min = 1, max = 50) int nombreDeParts) {

        List<BigDecimal> parts = Repartition.equitable(total, nombreDeParts);

        assertThat(parts).hasSize(nombreDeParts);
        assertThat(parts.stream().reduce(BigDecimal.ZERO, BigDecimal::add)).isEqualByComparingTo(total);
        assertThat(ecartMax(parts)).isLessThanOrEqualTo(new BigDecimal("0.01"));
    }

    @Property
    void aller_retour_json(@ForAll("commandes") Commande commande) throws Exception {
        assertThat(mapper.readValue(mapper.writeValueAsString(commande), Commande.class)).isEqualTo(commande);
    }

    @Provide
    Arbitrary<Commande> commandes() {
        return Combinators.combine(
            Arbitraries.strings().ofMinLength(1).ofMaxLength(40),          // Unicode inclus
            Arbitraries.bigDecimals().between(BigDecimal.ZERO, new BigDecimal("99999")).ofScale(2)
        ).as(Commande::new);
    }
}
```

TypeScript — fast-check :

```ts
import fc from "fast-check";
test("slugify est idempotent", () => {
  fc.assert(fc.property(fc.string(), (s) => slugify(slugify(s)) === slugify(s)));
});
```

Python — Hypothesis :

```python
from hypothesis import given, strategies as st

@given(st.lists(st.integers()))
def test_tri_est_ordonne_et_conserve_les_elements(xs):
    resultat = mon_tri(xs)
    assert sorted(xs) == resultat
```

## 7. Intégration CI

- PR : nombre d'essais modéré (100 à 1 000), graine journalisée, **bloquant**.
- Nuit : nombre d'essais élevé pour chercher plus loin.
- Les contre-exemples trouvés deviennent des tests d'exemple.

## 8. Définition de « fini »

- Chaque fonction candidate du domaine cœur a au moins une propriété pertinente.
- Les générateurs couvrent les contraintes métier et les cas hostiles.
- Les échecs sont rejouables (graine).

## 9. Pièges

- Propriété qui réimplémente le code testé (on teste le code contre lui-même).
- Générateurs trop étroits (jamais de chaîne vide, jamais d'Unicode).
- Filtrer massivement les entrées générées (`assume`) au lieu d'écrire un générateur adapté.
- Durée excessive en PR.

## 10. Dosage par profil

- **Startup** : sur les 2 ou 3 fonctions les plus critiques (argent, sérialisation).
- **Scale-up** : systématique sur mappers, parseurs et calculs ; tests à états sur les objets à cycle de vie.
- **Régulé** : en complément de la vérification formelle et de la couverture structurelle.
