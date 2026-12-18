# Fuzzing (`--type fuzzing`)

> Injecter massivement des entrées mutées, guidées par la couverture de code, pour faire planter parseurs, décodeurs et protocoles qui traitent des données non fiables. Fonctionnel (robustesse) et sécurité (vulnérabilités) à la fois.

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

- **Prouve** : qu'après des millions d'entrées, le code ne plante pas, ne boucle pas, ne dépasse pas la mémoire et ne viole pas les assertions de sûreté (sanitizers) ; chaque crash trouvé est reproductible.
- **Ne prouve pas** : l'absence de bugs logiques qui ne provoquent ni crash ni violation d'assertion ; la profondeur atteinte dépend du temps et des graines.

## 2. Quand l'utiliser — signaux

- Parseurs maison (formats de fichiers, protocoles, expressions, DSL, CSV/JSON/XML personnalisés).
- Désérialisation (`ObjectInputStream`, pickle, YAML non sûr), décodage d'images, PDF, archives.
- Upload de fichiers, traitement de messages d'origine externe.
- Code C/C++ ou `unsafe` Rust exposé à des entrées externes → **P0**.
- API exposée avec une spec → fuzzing de spec (voir `types/05-api.md`, Schemathesis).

## 3. Pourquoi

- Les entrées non fiables provoquent des plantages et des failles que seuls des volumes massifs d'entrées mutées trouvent.
- À mai 2025, OSS-Fuzz (Google) avait contribué à identifier et corriger plus de 13 000 vulnérabilités et 50 000 bugs dans 1 000 projets open source.
- La sûreté mémoire (Rust, Go) ne remplace pas le fuzzing : panics, boucles infinies, blocs `unsafe` et erreurs logiques restent.

## 4. Outils par stack

| Stack | Outil |
|---|---|
| Java / JVM | Jazzer (intégration JUnit 5 `@FuzzTest`, fournisseurs de données, détecteurs d'injection) |
| C / C++ | libFuzzer, AFL++, honggfuzz + sanitizers (ASan, UBSan, MSan) |
| Rust | cargo-fuzz (libFuzzer), afl.rs |
| Go | fuzzing natif `go test -fuzz` (Go 1.18+) |
| Python | Atheris |
| JS / TS | Jazzer.js |
| .NET | SharpFuzz |
| API HTTP | Schemathesis, RESTler |
| Projets open source | OSS-Fuzz, ClusterFuzzLite (en CI) |

## 5. Procédure d'implémentation par un agent

1. Identifier les **points d'entrée** de données non fiables (fonctions qui prennent `byte[]`, `String`, `InputStream`).
2. Écrire un **harnais** par point d'entrée : il reçoit les octets du fuzzer, appelle la fonction, et laisse remonter les exceptions inattendues (les exceptions de validation attendues sont capturées).
3. Fournir un **corpus initial** de vrais exemples valides (fichiers d'exemple, captures) et un dictionnaire de mots-clés du format.
4. Ajouter des assertions de propriétés quand c'est possible (aller-retour, invariants) pour trouver aussi des bugs logiques.
5. Lancer localement avec une durée bornée ; minimiser chaque crash, le transformer en test de non-régression, corriger.
6. Ne fuzzer que du code et des environnements confiés ; jamais un service tiers.

## 6. Exemples

Java — Jazzer avec JUnit 5 :

```java
class ParseurFactureFuzzTest {
    @FuzzTest(maxDuration = "60s")
    void ne_plante_jamais(FuzzedDataProvider data) {
        String entree = data.consumeRemainingAsString();
        try {
            Facture f = ParseurFacture.parser(entree);
            // propriété : ce qui est parsé se reformate et se reparse à l'identique
            assertThat(ParseurFacture.parser(f.formater())).isEqualTo(f);
        } catch (FormatInvalideException attendue) {
            // entrée rejetée proprement : comportement correct
        }
    }
}
```

Go — fuzzing natif :

```go
func FuzzParseMontant(f *testing.F) {
    f.Add("12,50 €")
    f.Fuzz(func(t *testing.T, s string) {
        m, err := ParseMontant(s)
        if err == nil && ParseMontantMust(m.String()) != m {
            t.Fatalf("aller-retour cassé pour %q", s)
        }
    })
}
```

Rust — cargo-fuzz :

```rust
#![no_main]
use libfuzzer_sys::fuzz_target;
fuzz_target!(|data: &[u8]| { let _ = mon_crate::decoder(data); });
```

## 7. Intégration CI

- PR : courte session (1 à 5 min) sur les harnais touchés par le diff (ClusterFuzzLite, Jazzer en mode régression qui rejoue le corpus) — bloquant sur un nouveau crash.
- Nuit / continu : sessions longues, corpus conservé et enrichi.
- Les crashs reproduits deviennent des fichiers de corpus de régression versionnés.

## 8. Définition de « fini »

- Chaque point d'entrée de données non fiables a un harnais et un corpus.
- Aucun crash connu non corrigé ; corpus de régression rejoué en PR.

## 9. Pièges

- Harnais qui avale toutes les exceptions : le fuzzer ne trouve plus rien.
- Corpus vide : le fuzzer piétine à la surface du format.
- Sessions trop courtes pour conclure ; ou trop longues en PR.
- Fuzzer contre un environnement partagé ou de production.

## 10. Dosage par profil

- **Startup** : seulement si parseurs maison ou C/C++ exposé ; sinon fuzzing de spec d'API.
- **Scale-up** : harnais sur les parseurs et la désérialisation, ClusterFuzzLite en CI.
- **Régulé / embarqué** : fuzzing continu des protocoles et interfaces, avec sanitizers.
