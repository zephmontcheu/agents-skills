# Tests de performance : charge, stress, endurance, pic, volume (`--type performance`)

> Vérifier que le système respecte ses objectifs de latence, de débit et d'erreurs sous une charge réaliste, trouver son plafond et sa façon de céder, et détecter les dérives dans le temps. Confondre les types de tests de performance est la première cause de mauvais diagnostics.

## Sommaire
1. Ce que ça prouve (et ne prouve pas)
2. Quand l'utiliser — signaux
3. Pourquoi : les profils de charge
4. Outils par stack
5. Procédure d'implémentation par un agent
6. Exemples
7. Intégration CI
8. Définition de « fini »
9. Pièges
10. Dosage par profil

---

## 1. Ce que ça prouve (et ne prouve pas)

- **Prouve** : les SLO (latence p95/p99, débit, taux d'erreur) sous une charge donnée ; le point de rupture et la qualité de la dégradation ; l'absence de dérive (fuites) sur la durée.
- **Ne prouve pas** : le comportement sous une charge différente de celle modélisée, ni avec les données et réseaux réels (d'où l'observabilité en production).

## 2. Quand l'utiliser — signaux

- Service exposé à Internet ; SLA contractuel ; lancement, campagne, soldes, rentrée.
- Autoscaling, serverless (cold starts), files de messages.
- Requêtes lourdes, ORM avec risques de N+1, pagination, exports.
- Incidents de lenteur, de timeouts ou de mémoire.
- Optimisation annoncée dans une PR (mesurer avant/après).

## 3. Pourquoi : les profils de charge

| Type | Profil | Durée typique | Question et défauts révélés |
|---|---|---|---|
| **Charge** (load) | montée au pic attendu (ou 1,5×), plateau | 15–60 min | Les SLO tiennent-ils ? Régressions de latence |
| **Stress** (rupture) | montée continue au-delà du pic (2×–3×+) | jusqu'au point d'inflexion | Où est le plafond ? Dégradation gracieuse (délestage 503) ou catastrophique (spirale de timeouts) ? |
| **Endurance** (soak) | charge modérée constante | 2 à 24 h+ | Le système dérive-t-il ? Fuites mémoire, descripteurs, connexions DB, disque |
| **Pic** (spike) | saut quasi instantané (ex. 10× en 30 s) puis retombée | minutes | L'autoscaling réagit-il ? Tempêtes de cold starts, débordement de files, reprise |
| **Volume** | base peuplée à ~2× la volumétrie de prod | — | Plans `EXPLAIN`, index, saturation des pools |
| **Scalabilité** | paliers de ressources | — | Le débit croît-il avec les instances ? |

**Modèle d'arrivée ouvert** (requêtes émises à taux fixe, indépendamment du temps de réponse) : indispensable pour simuler un trafic Internet et révéler la saturation ; un modèle fermé (N utilisateurs qui attendent la réponse) masque l'effondrement.

## 4. Outils par stack

| Outil | Quand le choisir |
|---|---|
| **Grafana k6** (binaire Go, scripts JS/TS, seuils bloquants natifs) | Choix par défaut pour API et applications web modernes ; une machine simule 10 000+ utilisateurs virtuels selon des retours terrain |
| **Gatling** (DSL Java, Kotlin, Scala) | Équipes JVM, injections extrêmes, rapports détaillés |
| **Locust** (Python) | Équipes Python, comportements sur mesure |
| **Apache JMeter** | Protocoles non HTTP (JDBC, JMS, LDAP, SOAP), parcs existants ; modèle un thread par utilisateur coûteux |
| **JMH** (Java), `pytest-benchmark`, `go test -bench`, Criterion (Rust), Vitest bench | Micro-benchmarks de fonctions (avant/après) |
| Profilage | async-profiler, JFR (Java), py-spy, `pprof`, flamegraphs ; en continu : Pyroscope, Parca (`types/22-observabilite-production.md`) |

## 5. Procédure d'implémentation par un agent

1. **Définir les objectifs** : SLO par endpoint critique (ex. p95 < 300 ms, erreurs < 0,5 % à 200 req/s). Sans objectif, pas de seuil, pas de test utile.
2. **Modéliser la charge** à partir des logs ou de l'analytique : mix des endpoints, débit au pic, tailles de données ; sinon hypothèses explicites.
3. **Préparer un environnement confié** aussi proche que possible de la prod (taille, données synthétiques à volumétrie réaliste) ; jamais la production sans accord explicite et condition d'arrêt.
4. **Écrire les scénarios** k6/Gatling avec modèle ouvert (`constant-arrival-rate`, `ramping-arrival-rate`), données variées (pas toujours le même identifiant en cache), vérifications de réponse, seuils.
5. **Corréler** avec les métriques serveur (CPU, mémoire, pools, DB, GC) via Prometheus/Grafana ; un test de charge sans métriques serveur ne permet pas de diagnostiquer.
6. **Analyser** : où la latence monte, quelle ressource sature, comment le système cède ; proposer les corrections ; mesurer à nouveau.
7. Créer trois variantes : **smoke** (60 s, 1–5 VU), **charge** (10–30 min), **soak/stress** (nuit).

## 6. Exemples

k6 — charge en modèle ouvert avec seuils :

```js
import http from "k6/http";
import { check } from "k6";

export const options = {
  scenarios: {
    charge: {
      executor: "ramping-arrival-rate",
      startRate: 10, timeUnit: "1s", preAllocatedVUs: 50, maxVUs: 500,
      stages: [{ target: 200, duration: "5m" }, { target: 200, duration: "15m" }, { target: 0, duration: "2m" }],
    },
  },
  thresholds: {
    http_req_failed: ["rate<0.005"],
    "http_req_duration{endpoint:catalogue}": ["p(95)<300", "p(99)<800"],
  },
};

export default function () {
  const id = Math.floor(Math.random() * 10000);
  const r = http.get(`${__ENV.BASE_URL}/api/produits/${id}`, { tags: { endpoint: "catalogue" } });
  check(r, { "200 ou 404": (res) => res.status === 200 || res.status === 404 });
}
```

Java — Gatling (DSL Java) :

```java
public class CatalogueSimulation extends Simulation {
    HttpProtocolBuilder protocole = http.baseUrl(System.getenv("BASE_URL"));
    Iterator<Map<String, Object>> ids =
        Stream.generate(() -> Map.<String, Object>of("id", ThreadLocalRandom.current().nextInt(10_000))).iterator();

    ScenarioBuilder scn = scenario("catalogue")
        .feed(ids)
        .exec(http("produit").get("/api/produits/#{id}").check(status().in(200, 404)));

    { setUp(scn.injectOpen(rampUsersPerSec(10).to(200).during(300), constantUsersPerSec(200).during(900)))
        .protocols(protocole)
        .assertions(global().responseTime().percentile(95).lt(300), global().failedRequests().percent().lt(0.5)); }
}
```

Java — micro-benchmark JMH (avant/après une optimisation) :

```java
@BenchmarkMode(Mode.AverageTime) @OutputTimeUnit(TimeUnit.MICROSECONDS) @State(Scope.Benchmark)
public class SerialisationBench {
    Commande c = Commande.exemple();
    @Benchmark public String jackson() throws Exception { return mapper.writeValueAsString(c); }
}
```

## 7. Intégration CI

- **PR** : smoke k6 de 60 s avec seuils **bloquants** (détecte les régressions grossières).
- **Merge sur main** : charge complète 10 à 30 min sur un environnement dédié.
- **Nuit** : soak et stress, corrélés aux métriques serveur ; résultats suivis dans le temps.
- Micro-benchmarks : sur les PR qui annoncent une optimisation, avec comparaison avant/après.

## 8. Définition de « fini »

- SLO écrits ; scénarios en modèle ouvert ; seuils qui font échouer la CI.
- Trois cadences en place (smoke, charge, soak/stress).
- Rapport avec la ressource limitante identifiée et le comportement à la rupture.

## 9. Pièges

- Toujours la même requête (tout sert depuis le cache).
- Générateur de charge saturé avant le système testé (surveiller sa CPU).
- Moyenne au lieu des percentiles.
- Tester depuis la même machine que le serveur.
- Lancer un test de charge contre la production ou un tiers (paiement, email) sans accord.

## 10. Dosage par profil

- **Startup** : smoke k6 en PR + un test de charge avant chaque lancement important.
- **Scale-up** : trois cadences, budgets de performance par service, profilage continu.
- **Régulé** : + campagnes de capacité documentées (DORA exige des tests de performance dans le programme de résilience).
