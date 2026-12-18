# Vérification formelle et model checking (`--type formel`)

> Prouver mathématiquement des propriétés sur **tous** les états ou toutes les entrées possibles, au lieu d'un échantillon. Réservée aux zones où un bug coûte très cher et où les tests ne peuvent pas explorer l'espace d'états.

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

- **Prouve** : qu'une spécification (TLA+) ou un code (Kani, Dafny, Frama-C, Verus, JML) respecte des invariants dans tous les états explorés ou pour toutes les entrées bornées.
- **Ne prouve pas** : que la spécification décrit bien le système réel (écart modèle/implémentation pour TLA+), ni ce qui sort des bornes choisies.

## 2. Quand l'utiliser — signaux

- Protocoles distribués : réplication, consensus, verrous distribués, sagas, files exactement-une-fois, migrations en ligne.
- Concurrence complexe (verrous fins, lock-free, `CompletableFuture` imbriqués, goroutines, `tokio`).
- Code critique : sûreté (embarqué, médical), cryptographie, moteurs de calcul financier.
- Code Rust avec `unsafe` ou arithmétique sensible au dépassement.
- Code généré par IA dans une zone critique (vérifier des invariants globaux plutôt que relire ligne à ligne).

## 3. Pourquoi

- Certains bugs n'apparaissent qu'avec une séquence précise d'événements concurrents : AWS utilise TLA+/PlusCal depuis plus de dix ans sur S3, DynamoDB et EBS ; la spécification DynamoDB (939 lignes) a révélé un bug de perte de données en réplication qui demandait une séquence exacte de 35 étapes, indétectable par tests ou revues.
- **Kani** (model checker open source d'AWS pour Rust) vérifie le code réel en CI : Firecracker, s2n-quic et plus de 16 000 harnais de la bibliothèque standard Rust, avec des dépassements arithmétiques trouvés qui avaient échappé aux tests et au fuzzing.
- **Shuttle** explore de façon rejouable les entrelacements de threads en Rust asynchrone.

## 4. Outils par stack

| Cible | Outil |
|---|---|
| Conception de systèmes distribués (indépendant du langage) | TLA+ / PlusCal (TLC, Apalache), P language |
| Java | JML + OpenJML, KeY ; **jcstress** (tests de stress de concurrence du JDK, pas une preuve mais très efficace sur le modèle mémoire) ; Java PathFinder |
| Rust | Kani (model checking borné), Shuttle et loom (concurrence), Verus, Creusot, Prusti |
| C | Frama-C (WP, EVA), CBMC |
| Langages vérifiés | Dafny, Lean 4, Coq/Rocq, F*, Isabelle |
| Ada | SPARK |

## 5. Procédure d'implémentation par un agent

1. **Délimiter** : une seule propriété critique d'un seul composant (« un paiement n'est jamais débité deux fois », « aucune perte d'écriture lors d'un basculement »).
2. **Écrire les invariants en langage naturel**, les faire valider par l'équipe.
3. **Choisir le niveau** :
   - conception distribuée → spécification TLA+ du protocole, avec états, actions et invariants ; TLC sur un petit modèle (2–3 nœuds, quelques messages) ;
   - code Rust → harnais Kani sur les fonctions arithmétiques ou `unsafe` ;
   - concurrence JVM → tests jcstress sur les classes partagées ;
   - code critique C → Frama-C / CBMC.
4. Exécuter, lire le contre-exemple (trace d'états), corriger la conception ou le code.
5. Relier le modèle au code : tests (property-based, scénarios) qui rejouent les traces intéressantes ; revue quand le protocole change.
6. Documenter les hypothèses et les bornes.

## 6. Exemples

TLA+ — invariant de non double débit (extrait) :

```tla
VARIABLES debits, demandes
TypeOK == debits \subseteq Paiements
PasDeDoubleDebit == \A p \in Paiements : Cardinality({d \in DebitsLog : d.paiement = p}) <= 1
Next == \/ \E p \in Paiements : RecevoirDemande(p)
        \/ \E p \in Paiements : Debiter(p)
        \/ \E p \in Paiements : Rejouer(p)      \* redélivrance du message
Spec == Init /\ [][Next]_<<debits, demandes>>
THEOREM Spec => []PasDeDoubleDebit
```

Rust — harnais Kani :

```rust
#[cfg(kani)]
#[kani::proof]
fn repartition_ne_deborde_pas() {
    let total: u64 = kani::any();
    let parts: u64 = kani::any();
    kani::assume(parts > 0 && parts <= 100);
    let r = repartir(total, parts);
    assert!(r.iter().map(|x| *x as u128).sum::<u128>() == total as u128);
}
```

Java — jcstress, compteur partagé :

```java
@JCStressTest
@Outcome(id = "2", expect = Expect.ACCEPTABLE, desc = "les deux incréments sont visibles")
@Outcome(expect = Expect.FORBIDDEN, desc = "incrément perdu")
@State
public class CompteurStress {
    private final Compteur compteur = new Compteur();
    @Actor public void a1() { compteur.incrementer(); }
    @Actor public void a2() { compteur.incrementer(); }
    @Arbiter public void lire(I_Result r) { r.r1 = compteur.valeur(); }
}
```

## 7. Intégration CI

- Kani, jcstress, Frama-C : jobs dédiés (nuit ou PR touchant les fichiers concernés), car longs.
- TLA+ : vérification relancée quand la spécification change ; la spec est versionnée à côté du code.

## 8. Définition de « fini »

- La propriété critique est écrite, vérifiée, et ses hypothèses et bornes sont documentées.
- Les contre-exemples trouvés ont donné lieu à des corrections et à des tests.

## 9. Pièges

- Vouloir tout prouver : se limiter à une propriété à fort enjeu.
- Modèle TLA+ qui diverge du code au fil du temps.
- Bornes trop petites qui ne couvrent pas le cas réel.
- Recommander cette technique à une équipe sans tests d'intégration fiables.

## 10. Dosage par profil

- **Startup** : non, sauf produit fondé sur un protocole distribué ou de la crypto.
- **Scale-up** : ciblé sur un protocole ou un composant à fort enjeu ; jcstress sur les classes concurrentes.
- **Régulé / critique** : attendu sur les fonctions de sûreté (avec qualification des outils).
