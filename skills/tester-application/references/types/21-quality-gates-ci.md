# Portes de qualité CI/CD et vitesse du pipeline (`--type quality-gates`)

> Une pipeline rapide mais sans porte bloquante ne fait qu'accélérer la mise en production de défauts. Ce fichier dit quelles portes poser, à quel étage, et comment garder le pipeline rapide quand la suite grossit.

## Sommaire
1. Ce que ça prouve (et ne prouve pas)
2. Quand l'utiliser — signaux
3. Pourquoi
4. Les étages et leurs portes
5. Procédure d'implémentation par un agent
6. Optimiser le temps de CI
7. Admission Kubernetes
8. Exemples
9. Pièges
10. Dosage par profil

---

## 1. Ce que ça prouve (et ne prouve pas)

- **Prouve** : qu'aucun artefact n'est promu sans avoir franchi des critères objectifs (tests, analyse, sécurité, contrats, performance, politiques d'infrastructure).
- **Ne prouve pas** : plus que ce que valent les tests et analyses qui alimentent les portes.

## 2. Quand l'utiliser — signaux

- Pas de CI, ou CI qui ne bloque pas la fusion ; branches protégées absentes.
- Tests lancés manuellement ; étapes en `continue-on-error` / `allow_failure`.
- CI de PR > 15 minutes ; files d'attente ; développeurs qui contournent.
- Kubernetes sans politique d'admission.

## 3. Pourquoi

- La porte transforme un test en garantie : sans blocage, les échecs deviennent du bruit.
- Le temps de retour conditionne l'adoption : au-delà de 10–15 min, les développeurs empilent les changements et contournent.

## 4. Les étages et leurs portes

| Étage | Contenu | Bloquant ? | Cible de durée |
|---|---|---|---|
| Pré-commit (local) | formatage, lint rapide, secrets | conseillé | secondes |
| PR | compilation/typage, statique + porte SonarQube Clean as You Code, unitaires, intégration, API, contrats consommateur, SAST/SCA/secrets/IaC, axe-core, smoke k6 60 s, smoke E2E | **oui** | < 10 min |
| Merge sur main | E2E complets multi-navigateurs, vérification des contrats fournisseur, charge k6 10–30 min, mutation incrémentale, build signé + SBOM + provenance | **oui** pour la promotion | < 30 min |
| Nuit | soak, stress, fuzzing long, DAST, mutation complète du cœur, régression complète si TIA en PR | alerte + ticket | — |
| Déploiement | `can-i-deploy`, admission (signature, politiques), smoke post-déploiement, analyses canary | **oui** | — |

Porte SonarQube Clean as You Code par défaut : zéro nouveau bug ou vulnérabilité, note A en fiabilité, sécurité et maintenabilité, duplication maîtrisée, security hotspots revus, couverture ≥ 80 % sur le nouveau code.

## 5. Procédure d'implémentation par un agent

1. Lire la CI existante ; repérer les étapes non bloquantes et les tests jamais lancés.
2. Organiser les étages selon §4 ; séparer unitaires et intégration (Maven Surefire `*Test` / Failsafe `*IT` ; projets Vitest ; marqueurs pytest).
3. Activer la **protection de branche** (checks obligatoires) — action de configuration de la forge, à confirmer avec l'équipe.
4. Rendre chaque porte **déterministe** (pas de test instable en porte bloquante : quarantaine gouvernée, `strategie/metriques-et-flaky.md`).
5. Publier les rapports (JUnit XML, couverture, SARIF pour la sécurité) pour qu'ils s'affichent dans la PR.
6. Mesurer la durée par étage ; appliquer §6 si nécessaire.

## 6. Optimiser le temps de CI

- **Sharding parallèle** : divise le temps horloge par le nombre de nœuds (pas les minutes facturées). Playwright `--shard`, Gradle/Maven parallèles, pytest-xdist, Vitest `--shard`.
- **Test Impact Analysis déterministe** : n'exécuter que les tests liés aux fichiers modifiés (`bazel query`, `nx affected`, cache Turborepo, Gradle build cache) ; garder une exécution complète au moins quotidienne.
- **Sélection prédictive par ML** (CloudBees Smart Tests, Develocity Predictive Test Selection) : chez Meta, coût d'infrastructure de test divisé par deux avec plus de 95 % de détection conservée.
- Caches de dépendances, images de build préparées, conteneurs Testcontainers réutilisés, E2E limités aux parcours critiques.

## 7. Admission Kubernetes

- **Pod Security Admission** natif (Privileged, Baseline, Restricted — viser Restricted en production) : limité aux Pods, sans mutation ni génération.
- **Kyverno** (YAML natif Kubernetes : valider, muter, générer, vérifier les signatures d'images) ou **OPA Gatekeeper** (Rego, utile pour mutualiser des règles Kubernetes, Terraform, Envoy, API).
- Toute nouvelle politique d'abord en mode **audit**, puis **enforce** ; webhook d'admission en haute disponibilité pour ne jamais bloquer les livraisons ni basculer en fail-open.
- Tester les politiques elles-mêmes (Kyverno CLI `kyverno test`, `gator verify` pour Gatekeeper).

## 8. Exemples

GitHub Actions — étage PR Java (extrait) :

```yaml
jobs:
  pr:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@<sha>
      - uses: actions/setup-java@<sha>
        with: { distribution: temurin, java-version: "21", cache: maven }
      - name: Unitaires + intégration (Testcontainers)
        run: mvn -B verify          # Surefire (*Test) puis Failsafe (*IT), échec = PR bloquée
      - name: Porte qualité
        run: mvn -B sonar:sonar -Dsonar.qualitygate.wait=true
      - name: Smoke performance
        run: k6 run --quiet perf/smoke.js
```

Kyverno — images signées obligatoires (en audit d'abord) :

```yaml
apiVersion: kyverno.io/v1
kind: ClusterPolicy
metadata: { name: images-signees }
spec:
  validationFailureAction: Audit      # passer à Enforce après observation (versions récentes : failureAction par règle)
  webhookTimeoutSeconds: 15
  rules:
    - name: verifier-signature
      match: { any: [{ resources: { kinds: [Pod] } }] }
      verifyImages:
        - imageReferences: ["registry.exemple.test/*"]
          attestors: [{ entries: [{ keyless: { issuer: "https://token.actions.githubusercontent.com", subject: "https://github.com/acme/*" } }] }]
```

## 9. Pièges

- `continue-on-error: true` sur les tests « temporairement ».
- Porte de couverture globale (bloque à cause du code ancien) au lieu de porte sur le nouveau code.
- Retries automatiques en porte bloquante.
- Politique d'admission passée directement en enforce (blocage de la production).
- TIA sans exécution complète périodique (des régressions passent).

## 10. Dosage par profil

- **Startup** : étage PR bloquant complet, protection de branche, < 10 min.
- **Scale-up** : + étages merge/nuit, TIA et sharding, Kyverno Restricted, `can-i-deploy`.
- **Régulé** : + séparation des pouvoirs (qui approuve la promotion), preuves archivées, outils qualifiés.
