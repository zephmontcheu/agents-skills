# Tests en production : observabilité, synthétique, RUM, profilage et SLO (`--type observabilite`)

> Aucun environnement de pré-production ne reproduit la diversité des réseaux, des données, des pics et des comportements réels. Le Shift-Right valide le service en continu en conditions réelles et détecte les dégradations avant les utilisateurs.

## Sommaire
1. Ce que ça prouve (et ne prouve pas)
2. Quand l'utiliser — signaux
3. Pourquoi
4. Outils
5. Procédure d'implémentation par un agent
6. Exemples
7. Intégration
8. Définition de « fini »
9. Pièges
10. Dosage par profil

---

## 1. Ce que ça prouve (et ne prouve pas)

- **Synthetic monitoring** : un parcours scripté fonctionne en continu depuis plusieurs régions, même sans trafic.
- **RUM** (Real User Monitoring) : ce que vivent réellement les utilisateurs (Core Web Vitals, TTFB, erreurs JavaScript) selon navigateur, appareil, réseau.
- **Profilage continu** : quelle fonction consomme CPU et mémoire en production ; régressions entre versions.
- **SLO et budgets d'erreur** : si la fiabilité promise est tenue, et à quelle vitesse elle se dégrade.
- **Ne prouvent pas** : la correction fonctionnelle détaillée ; ils détectent et localisent, ils ne remplacent pas les tests en amont.

## 2. Quand l'utiliser — signaux

- Service en production sans traces, métriques ni alertes autres que « CPU > 80 % ».
- Absence d'OpenTelemetry, Micrometer, Prometheus, Sentry/équivalent.
- Incidents signalés par les clients avant les alertes.
- Volonté de faire du canary automatisé ou du chaos (prérequis).

## 3. Pourquoi

- L'observabilité s'unifie autour d'**OpenTelemetry** sur quatre signaux corrélés (métriques, traces distribuées, logs, profils), avec instrumentation sans modification de code via eBPF (OpenTelemetry eBPF Instrumentation / OBI pour les traces et métriques RED) complétée par les SDK pour le contexte métier.
- **Profilage continu eBPF** : échantillonnage typique à 99 Hz (évite la résonance avec les horloges noyau à 100 Hz), surcharge < 1 % CPU (2–5 % pour les profileurs de runtime), généralement < 50 Mo de RAM par pod ; flamegraphs différentiels avant/après déploiement pour isoler une régression.
- **Alertes sur SLO** plutôt que sur seuils machine : un SLO de 99,9 % sur 30 jours alloue environ 43 minutes de budget d'erreur ; l'alerte **multi-fenêtres sur le taux de consommation (burn rate)** n'appelle l'astreinte que si le SLO est réellement menacé (un burn rate de 10 épuise le budget en un dixième de la fenêtre) et fournit un critère objectif entre livrer vite et geler pour stabiliser.

## 4. Outils

| Besoin | Outils |
|---|---|
| Instrumentation | OpenTelemetry SDK et agent Java, Micrometer (Spring), OBI (eBPF) |
| Stockage et visualisation | Prometheus, Grafana, Tempo/Jaeger, Loki, ou plateforme APM |
| Profilage continu | Grafana Pyroscope (lien span lent → flamegraph, SDK multi-langages), Parca (CNCF, eBPF à l'échelle du nœud), JFR + async-profiler (Java) |
| Synthétique | Checkly (Playwright), Grafana Synthetic Monitoring (k6), Datadog/New Relic Synthetics, Uptime Kuma (simple) |
| RUM | Grafana Faro, Sentry, Datadog RUM, SpeedCurve ; `web-vitals` |
| Erreurs | Sentry, Rollbar |
| Alertes SLO | Sloth, Pyrra, OpenSLO, règles Prometheus multi-fenêtres |

## 5. Procédure d'implémentation par un agent

1. **Instrumenter** : agent ou SDK OpenTelemetry ; attributs métier sur les spans critiques (tenant, type d'opération) sans données personnelles.
2. **Définir 2 à 4 SLI/SLO** par service à partir des parcours critiques (disponibilité et latence des requêtes réussies).
3. **Écrire les alertes burn rate multi-fenêtres** (rapide : 1 h/5 min ; lente : 6 h/30 min) et les **tester** : injecter des erreurs sur un environnement confié et vérifier que l'alerte se déclenche, puis s'éteint.
4. **Sondes synthétiques** : réutiliser 2 ou 3 tests E2E smoke (Playwright/k6) comme sondes toutes les 1 à 5 minutes depuis plusieurs régions, avec un compte synthétique dédié.
5. **RUM** sur le front, échantillonné, consentement respecté.
6. **Profilage continu** sur les services sensibles au coût ou à la latence ; comparer les flamegraphs avant/après chaque déploiement.
7. **Boucler** : chaque incident → test de non-régression, sonde ou alerte manquante ajoutée.

## 6. Exemples

Prometheus — alerte burn rate multi-fenêtres (SLO 99,9 %) :

```yaml
- alert: BudgetErreurConsommeVite
  expr: |
    (sum(rate(http_requests_total{job="api",code=~"5.."}[1h])) / sum(rate(http_requests_total{job="api"}[1h]))) > (14.4 * 0.001)
    and
    (sum(rate(http_requests_total{job="api",code=~"5.."}[5m])) / sum(rate(http_requests_total{job="api"}[5m]))) > (14.4 * 0.001)
  labels: { severity: page }
```

Java — span métier avec OpenTelemetry :

```java
Span span = tracer.spanBuilder("paiement.autoriser").setAttribute("paiement.moyen", moyen.name()).startSpan();
try (Scope ignored = span.makeCurrent()) {
    return autorisation.executer(commande);
} catch (Exception e) {
    span.recordException(e); span.setStatus(StatusCode.ERROR); throw e;
} finally { span.end(); }
```

Sonde synthétique Playwright (réutilise un smoke E2E) :

```ts
test("sonde : la connexion et le tableau de bord répondent", async ({ page }) => {
  await page.goto(process.env.BASE_URL + "/connexion");
  await page.getByLabel("Email").fill(process.env.SONDE_EMAIL!);
  await page.getByLabel("Mot de passe").fill(process.env.SONDE_PASSWORD!);
  await page.getByRole("button", { name: "Se connecter" }).click();
  await expect(page.getByRole("heading", { name: "Tableau de bord" })).toBeVisible({ timeout: 10_000 });
});
```

## 7. Intégration

- SLO et alertes versionnés avec le code (as-code), revus en PR.
- Sondes synthétiques déployées par le même pipeline que l'application.
- Analyses canary (`types/20-deploiement-progressif.md`) alimentées par ces métriques.

## 8. Définition de « fini »

- Traces et métriques sur les parcours critiques ; SLO écrits ; alertes burn rate testées.
- Sondes synthétiques sur les flux de revenu.
- Procédure « incident → test » en place.

## 9. Pièges

- Alerter sur des causes (CPU) plutôt que sur des symptômes (erreurs, latence vécues).
- Données personnelles dans les traces et les logs.
- Sondes avec de vrais comptes clients, ou qui faussent l'analytique.
- Profilage d'exécution non échantillonné en production (surcharge).

## 10. Dosage par profil

- **Startup** : OpenTelemetry + alertes SLO/budget d'erreur + sondes synthétiques des flux critiques.
- **Scale-up** : + RUM, profilage continu eBPF (Pyroscope/Parca), budgets par service.
- **Régulé** : + journaux inviolables (chaînes de hachage, WORM), SOC/XDR, preuves de surveillance.
