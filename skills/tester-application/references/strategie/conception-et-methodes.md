# Techniques de conception des cas de test et méthodes de travail (`--methode`)

> Une fois le type de test choisi, il faut décider **quels cas écrire**. Ce fichier donne les techniques normalisées (ISTQB CTFL v4.0.1, ISO/IEC/IEEE 29119-4) et les démarches collaboratives (TDD, BDD, ATDD, exploratoire, basée sur les risques). Un agent qui implémente des tests les applique pour éviter deux travers : les tests « chemin heureux » seulement, et l'explosion combinatoire.

## Sommaire
1. Boîte noire : partition, valeurs limites, tables de décision, transitions d'états, combinatoire
2. Boîte blanche : instructions, branches, MC/DC
3. Boîte grise
4. Techniques fondées sur l'expérience : error guessing, exploratoire (SBTM)
5. TDD
6. BDD et ATDD
7. Test fondé sur les risques
8. Checklist de conception d'un lot de tests

---

## 1. Boîte noire (à partir de la spécification)

**Partition en classes d'équivalence** : découper chaque entrée en classes traitées de la même façon ; un cas par classe valide et un par classe invalide.
Exemple (âge pour une inscription 18–120) : classes `< 18`, `18–120`, `> 120`, non numérique, vide.

**Analyse des valeurs limites (BVA)** : tester juste à la frontière, de chaque côté. Pour 18–120 : 17, 18, 120, 121 (variante à trois valeurs : 17, 18, 19 et 119, 120, 121). Les erreurs `>` / `>=` se cachent ici, et ce sont exactement celles que le mutation testing détecte.

**Tables de décision** : quand plusieurs conditions se combinent en règles métier, lister les conditions en lignes, les règles en colonnes, et un test par colonne utile.

| Condition / règle | R1 | R2 | R3 | R4 |
|---|---|---|---|---|
| Client premium | O | O | N | N |
| Panier > 100 € | O | N | O | N |
| **Remise** | 15 % | 5 % | 5 % | 0 % |

**Transitions d'états** : pour un objet à cycle de vie (commande : créée → payée → expédiée → livrée / annulée), tester chaque transition valide **et** les transitions interdites (expédier une commande annulée doit échouer).

**Combinatoire (pairwise)** : quand la matrice de configurations explose (navigateur × OS × langue × rôle), couvrir toutes les paires de valeurs plutôt que toutes les combinaisons ; outils : PICT, AllPairs, `@ParameterizedTest` alimenté par une table générée.

## 2. Boîte blanche (à partir du code)

- **Couverture d'instructions** : chaque ligne exécutée au moins une fois. Faible.
- **Couverture de branches/décisions** : chaque `if` pris dans les deux sens. Le minimum utile.
- **MC/DC** (Modified Condition/Decision Coverage) : chaque condition atomique montre qu'elle influe seule sur l'issue de la décision. Exigée pour les logiciels critiques (DO-178C niveau A). Pour `if (a && (b || c))`, il faut des paires de cas où seul `a`, seul `b`, seul `c` change et change le résultat.

La couverture renseigne sur ce qui est **exécuté**, jamais sur ce qui est **vérifié**. La compléter par le score de mutation (`types/10-mutation.md`).

## 3. Boîte grise

Connaître l'intérieur (schéma de données, API, configuration) mais tester par l'extérieur. Exemple : appeler l'API puis vérifier en base qu'une seule ligne a été écrite et que le champ d'audit est rempli. Particulièrement adaptée aux tests d'intégration et de sécurité (tester l'autorisation en connaissant les identifiants d'objets d'un autre locataire).

## 4. Techniques fondées sur l'expérience

**Error guessing** : lister les erreurs typiques du domaine et les tester (valeurs nulles, chaînes vides, Unicode, fuseaux, années bissextiles, 29 février, changement d'heure, montants négatifs, doubles soumissions, requêtes concurrentes, pagination au-delà de la fin).

**Tests exploratoires en sessions (SBTM)** : une charte (« explorer le paiement avec des cartes refusées pour découvrir les messages d'erreur incohérents »), une durée bornée (60 à 90 min), des notes, un débrief. Utile sur les zones neuves ou floues ; l'efficacité dépend fortement de l'expérience du testeur. Chaque bug trouvé devient un test automatisé. Voir `types/16-utilisabilite-exploratoire.md`.

## 5. TDD (Test-Driven Development)

Cycle rouge → vert → refactor : écrire un test qui échoue, le minimum de code pour le faire passer, puis nettoyer.
- **Effet mesuré** : les études industrielles (Microsoft, IBM, Ericsson) et la revue de Turhan et al. indiquent une baisse des défauts externes (jusqu'à −40 % dans l'étude IBM) contre un surcoût initial de développement de +15 % à +31 %.
- **Où l'appliquer** : domaine métier, calculs, parseurs, corrections de bugs (le test du bug d'abord).
- **Piège** : des tests écrits mécaniquement, collés à l'implémentation, donnent un score de mutation médiocre et freinent les refactorings. Tester le comportement observable, pas les appels internes.

## 6. BDD et ATDD

- **BDD** (Behavior-Driven Development, Dan North) : décrire les comportements attendus en langage partagé métier/QA/dev, au format Given/When/Then (Gherkin). Outils : Cucumber (JVM, JS), SpecFlow/Reqnroll (.NET), behave et pytest-bdd (Python), Karate (API).
- **ATDD** : les critères d'acceptation d'une story sont écrits en tests avant le développement, avec le métier.
- **Hybride recommandé** : TDD au niveau composant pour la rigueur technique, BDD au niveau scénario pour l'alignement fonctionnel.
- **Piège** : des milliers de scénarios Gherkin pilotant le navigateur = cornet de glace. Les scénarios BDD peuvent s'exécuter contre l'API ou le domaine, pas forcément l'UI.

```gherkin
Fonctionnalité: Remise client
  Scénario: un client premium avec un panier de plus de 100 € obtient 15 %
    Étant donné un client "premium"
    Et un panier de 120,00 €
    Quand il valide sa commande
    Alors la remise appliquée est de 18,00 €
```

## 7. Test fondé sur les risques

Allouer l'effort de test selon **impact × probabilité** (voir `strategie/selection.md` §4). Sources de probabilité : complexité, fréquence de modification (`git log`), historique de défauts (80 % des défauts se concentrent dans environ 20 % des modules), nouveauté technologique, code généré par IA. Sources d'impact : argent, données, sécurité, disponibilité, réglementation.

Les défauts de spécification s'échappent environ cinq fois plus que les bugs de codage (~23 % contre ~5 %) : un test dérivé d'une spec fausse valide l'erreur. D'où l'intérêt de la validation avec le métier (ATDD, UAT) et des tests exploratoires.

## 8. Checklist de conception d'un lot de tests

- [ ] Un cas nominal par classe valide, un cas par classe invalide.
- [ ] Les valeurs limites de chaque bornes (de chaque côté).
- [ ] Les combinaisons de règles (table de décision) ou les paires (pairwise) si la matrice explose.
- [ ] Les transitions interdites des objets à états.
- [ ] Les erreurs typiques du domaine (error guessing).
- [ ] Un test nommé d'après chaque bug corrigé.
- [ ] Des assertions sur le **résultat observable** (valeur, état, événement émis), pas sur les appels internes.
- [ ] Des noms de tests qui décrivent le comportement : `rejects_order_when_stock_is_insufficient`.
