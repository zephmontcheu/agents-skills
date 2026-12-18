# Déploiement progressif et tests en vol (`--type deploiement`)

> Environ 70 % des pannes en production viennent d'un changement (estimation du livre SRE de Google). Le déploiement moderne découple **déployer** du code et **exposer** une fonctionnalité, et teste chaque palier avant d'élargir.

## Sommaire
1. Ce que ça prouve (et ne prouve pas)
2. Quand l'utiliser — signaux
3. Pourquoi : les stratégies et leur rayon d'impact
4. Outils
5. Procédure d'implémentation par un agent
6. Exemples
7. Intégration CI/CD
8. Définition de « fini »
9. Pièges
10. Dosage par profil

---

## 1. Ce que ça prouve (et ne prouve pas)

- **Prouve** : que la nouvelle version démarre, répond sur ses parcours vitaux en conditions réelles, respecte ses métriques (erreurs, latence) sur une fraction du trafic, et qu'on sait revenir en arrière vite.
- **Ne prouve pas** : la correction fonctionnelle détaillée (rôle des étages précédents) ; un canary sur un trafic trop faible n'est pas statistiquement probant.

## 2. Quand l'utiliser — signaux

- Conteneurs, Kubernetes, Helm, Argo CD, Flux ; déploiements fréquents.
- Feature flags présents (Unleash, LaunchDarkly, OpenFeature, GrowthBook, Flagsmith).
- Réécriture majeure ou changement de moteur (shadow testing).
- Incidents au déploiement ; rollback lent ou jamais testé.
- Application mobile (pas de rollback possible sur les téléphones : déploiements par paliers des stores).

## 3. Pourquoi : les stratégies et leur rayon d'impact

| Stratégie | Bascule | Interruption | Rollback | Rayon d'impact | Cas d'usage et prérequis |
|---|---|---|---|---|---|
| Recreate | arrêt v1 puis démarrage v2 | oui | lent | 100 % | dev, batchs, changements non parallélisables |
| Rolling update (défaut Kubernetes) | remplacement progressif (`maxSurge`/`maxUnavailable`) | nulle si readiness fiables | moyen (`kubectl rollout undo`) | progressif | API stateless ; compatibilité v1 ↔ v2 obligatoire |
| Blue/Green | deux environnements, bascule du routeur | nulle | quasi instantané | 100 % à la bascule | flux critiques (paiement, auth) ; tests sur preview avant bascule ; coût d'infra doublé |
| Canary | routage pondéré 5 → 25 → 50 → 100 % piloté par métriques | nulle | rapide (poids à 0) | minimal au départ | trafic suffisant (1 % de 50 req/min ne prouve rien) |
| Shadow / traffic mirroring | copie asynchrone du trafic vers v2, réponses jetées | nulle | sans objet | 0 % | réécriture, migration de moteur ; attention aux doubles écritures |
| Feature flags / dark launch | code livré désactivé, activation par segment | nulle | instantané | chirurgical | combinable avec tout ; discipline contre la dette de flags |

## 4. Outils

- Kubernetes natif : RollingUpdate et Recreate seulement.
- **Argo Rollouts** : remplace `Deployment` par `Rollout`, interface web, plugin CLI, service preview, analyses Prometheus en ligne ou en arrière-plan ; naturel avec Argo CD.
- **Flagger** : observe un `Deployment` existant via une CRD `Canary`, webhooks pré/post-déploiement, intégré à Flux, Linkerd, Istio et Gateway API.
- Feature flags : OpenFeature (standard), Unleash, LaunchDarkly, GrowthBook, Flagsmith.
- Mobile : App Store Phased Releases, Google Play Staged Rollouts.
- Smoke post-déploiement : tests taggés `smoke` (`types/08-…`), collections Bruno/Newman, k6 smoke.

## 5. Procédure d'implémentation par un agent

1. **Readiness et liveness probes** fiables (readiness = prêt à servir, dépendances critiques comprises ; liveness = processus vivant, sans dépendances externes).
2. **Smoke post-déploiement** exécutable contre l'URL preview/canary, avec un **tenant synthétique dédié** et des jetons OIDC éphémères, pour ne contaminer ni la facturation ni l'analytique.
3. **Choisir la stratégie** selon le tableau §3 et le trafic ; écrire les critères d'analyse (taux d'erreur, p95, métriques métier) et les seuils d'arrêt.
4. **Automatiser le rollback** sur échec du smoke ou des analyses.
5. **Tester le rollback** lui-même : déployer volontairement une version défaillante sur un environnement confié et vérifier le retour automatique.
6. **Feature flags** : tester les deux états du flag (et l'état « fournisseur de flags indisponible » → valeur par défaut sûre) ; date d'expiration et propriétaire pour chaque flag.
7. **Compatibilité** : v1 et v2 cohabitent → contrats et schéma compatibles (`types/04-contrats.md`, `types/19-migrations-bdd.md`).

## 6. Exemples

Argo Rollouts — canary avec analyse Prometheus :

```yaml
apiVersion: argoproj.io/v1alpha1
kind: Rollout
spec:
  strategy:
    canary:
      steps:
        - setWeight: 5
        - analysis: { templates: [{ templateName: taux-erreur }] }
        - setWeight: 25
        - pause: { duration: 10m }
        - setWeight: 50
        - pause: { duration: 10m }
---
apiVersion: argoproj.io/v1alpha1
kind: AnalysisTemplate
metadata: { name: taux-erreur }
spec:
  metrics:
    - name: erreurs-5xx
      interval: 1m
      failureLimit: 2
      successCondition: result[0] < 0.01
      provider:
        prometheus:
          query: |
            sum(rate(http_server_requests_seconds_count{app="commandes",status=~"5..",role="canary"}[2m]))
            / sum(rate(http_server_requests_seconds_count{app="commandes",role="canary"}[2m]))
```

Java — les deux états d'un flag (OpenFeature) :

```java
@ParameterizedTest
@ValueSource(booleans = {true, false})
void le_paiement_fonctionne_avec_et_sans_le_nouveau_moteur(boolean nouveauMoteur) {
    fournisseurDeTest.set("nouveau-moteur-paiement", nouveauMoteur);
    assertThat(service.payer(commande()).statut()).isEqualTo(StatutPaiement.ACCEPTE);
}

@Test
void si_le_fournisseur_de_flags_est_indisponible_on_garde_l_ancien_moteur() {
    fournisseurDeTest.simulerPanne();
    assertThat(service.moteurUtilise()).isEqualTo("historique");
}
```

## 7. Intégration CI/CD

- Promotion de l'artefact uniquement si toutes les portes sont vertes (`types/21-quality-gates-ci.md`).
- Chaque palier : smoke + analyse automatique ; arrêt et rollback automatiques sur échec.
- `can-i-deploy` (contrats) avant le déploiement ; enregistrement du déploiement après.

## 8. Définition de « fini »

- Probes fiables ; smoke post-déploiement automatique sur chaque palier.
- Rollback automatisé **et testé**.
- Flags testés dans leurs deux états, avec propriétaire et date d'expiration.

## 9. Pièges

- Readiness qui répond OK avant que les connexions aux dépendances soient prêtes.
- Canary sur un trafic trop faible ou sans métriques segmentées par version.
- Shadow testing qui écrit en double dans la base ou envoie de vrais emails.
- Flags jamais retirés (dette, combinaisons non testées).
- Smoke post-déploiement qui crée de vraies commandes facturées.

## 10. Dosage par profil

- **Startup** : rolling update ou Blue/Green managé, smoke post-déploiement, rollback documenté et testé une fois.
- **Scale-up** : canary automatisé (Argo Rollouts ou Flagger + Prometheus), flags et dark launch.
- **Régulé** : multi-régions, shadow testing sur les réécritures critiques, séparation des pouvoirs et traces de chaque promotion.
