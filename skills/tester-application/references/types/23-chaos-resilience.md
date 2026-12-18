# Ingénierie du chaos, restauration et résilience (`--type chaos`)

> Vérifier **expérimentalement** que le système résiste aux pannes : injecter une défaillance réaliste à rayon d'impact minimal, avec une condition d'arrêt, et observer si l'état stable est maintenu. Inclut les tests de restauration de sauvegardes, de bascule et de renouvellement de certificats.

## Sommaire
1. Ce que ça prouve (et ne prouve pas)
2. Quand l'utiliser — signaux
3. Pourquoi
4. Outils
5. Procédure d'implémentation par un agent
6. Exemples
7. Cadence
8. Définition de « fini »
9. Pièges
10. Dosage par profil

---

## 1. Ce que ça prouve (et ne prouve pas)

- **Prouve** : que timeouts, retries, circuit breakers, autoscaling, bascules et procédures humaines fonctionnent face à une panne donnée ; que les sauvegardes se restaurent dans le délai voulu (RTO réel mesuré).
- **Ne prouve pas** : la résilience face à des pannes non expérimentées ; un succès en préproduction ne garantit pas la production.

## 2. Quand l'utiliser — signaux

- Microservices, dépendances réseau multiples, haute disponibilité promise (SLA).
- Retries et circuit breakers configurés mais jamais déclenchés (Resilience4j, Polly, etc.).
- Bases de données ou fichiers de valeur (toute production avec état).
- Certificats TLS renouvelés à la main.
- **Prérequis** : observabilité en place (`types/22-observabilite-production.md`) et condition d'arrêt automatique.

## 3. Pourquoi

- Les mécanismes de résilience non exercés échouent le jour où on en a besoin.
- **Ransomware** : selon le rapport Veeam 2025, 89 % des victimes ont vu leurs sauvegardes ciblées et seulement 10 % ont récupéré plus de 90 % de leurs données ; une analyse relayée par Hard2Bit relève un coût médian de reprise huit fois supérieur quand les sauvegardes sont compromises. Règle **3-2-1-1-0** : 3 copies, 2 supports, 1 hors site, 1 immuable ou isolée (WORM / S3 Object Lock en mode Compliance, identifiants séparés de la production), **0 erreur prouvée par des restaurations testées**.
- **Certificats** : 72 % des organisations ont subi une panne due à un certificat expiré (statistique relayée par PwC) ; la validité maximale passe à 100 jours en mars 2027 puis 47 jours en mars 2029 → automatisation ACME et tests de remplacement massif indispensables.

## 4. Outils

| Besoin | Outils |
|---|---|
| Chaos Kubernetes | Chaos Mesh (CNCF : Pod, Network, IO, Kernel, DNS, HTTP, Time), LitmusChaos (CNCF, workflows GitOps) |
| Chaos gouverné multi-environnements | Gremlin, Steadybit, Harness Chaos Engineering |
| Cloud AWS | AWS Fault Injection Service (alarmes CloudWatch comme condition d'arrêt) |
| Pannes réseau en développement et intégration | ToxiProxy (+ module Testcontainers), WireMock (fautes, latence) |
| Résilience applicative | Resilience4j (Java), Polly (.NET), tenacity (Python) — à tester |
| Certificats | cert-manager, certbot, Caddy ; surveillance externe des certificats servis |
| Sauvegardes | outils du SGBD, Velero (Kubernetes), stockage objet avec verrouillage |

## 5. Procédure d'implémentation par un agent

1. **Commencer au niveau intégration** (sans risque) : tests avec ToxiProxy/WireMock qui coupent, ralentissent ou corrompent une dépendance et vérifient timeouts, retries et dégradation gracieuse.
2. **Écrire une expérience** : hypothèse d'état stable mesurable (« p95 < 300 ms et erreurs < 1 % pendant la perte d'un pod »), panne injectée, rayon d'impact (un pod, un namespace de préprod), durée, **condition d'arrêt automatique** liée à une métrique.
3. Exécuter d'abord en **préproduction confiée** ; en production seulement avec accord explicite, rayon minimal et équipe présente.
4. **Game Day** : préparer le scénario, les rôles et les observations ; il teste aussi la réponse humaine (alertes, runbooks, communication).
5. **Restauration** : script qui restaure la dernière sauvegarde dans un environnement isolé, vérifie l'intégrité (comptage, sommes de contrôle, requêtes métier), mesure le RTO ; ordre en cas de sinistre : identité (AD/DNS/IdP) puis bases puis applications ; scanner l'environnement restauré.
6. **Certificats** : test qui vérifie la date d'expiration des certificats réellement servis (alerte à J-30 puis J-14) ; exercice de renouvellement forcé.
7. Chaque faiblesse trouvée → correction + test d'intégration qui la reproduit.

## 6. Exemples

Java — panne de dépendance avec ToxiProxy (Testcontainers) :

```java
@Test
void le_catalogue_repond_en_mode_degrade_si_redis_est_lent() throws IOException {
    redisProxy.toxics().latency("lent", ToxicDirection.DOWNSTREAM, 3_000);
    var reponse = client.get("/api/produits/SKU-1");
    assertThat(reponse.statusCode()).isEqualTo(200);                 // servi depuis la base
    assertThat(reponse.duree()).isLessThan(Duration.ofMillis(800));   // timeout du cache respecté
    redisProxy.toxics().get("lent").remove();
}
```

Chaos Mesh — perte de pods avec durée bornée :

```yaml
apiVersion: chaos-mesh.org/v1alpha1
kind: PodChaos
metadata: { name: perte-pod-commandes, namespace: preprod }
spec:
  action: pod-kill
  mode: one
  selector: { namespaces: [preprod], labelSelectors: { app: commandes } }
  duration: "5m"
```

Script de test de restauration (squelette) :

```bash
set -euo pipefail
debut=$(date +%s)
restaurer_derniere_sauvegarde --vers env-isole
psql "$DSN_ISOLE" -c "select count(*) from commandes" | verifier_superieur_a "$SEUIL"
verifier_sommes_de_controle
echo "RTO mesuré : $(( $(date +%s) - debut )) s"
```

## 7. Cadence

- Tests de pannes au niveau intégration : en CI (PR ou nuit).
- Expériences de chaos : régulières en préproduction ; Game Day trimestriel.
- Restauration : trimestrielle (startup), mensuelle automatisée (scale-up), plus exercices DR complets (régulé).
- Certificats : surveillance continue ; exercice de renouvellement massif annuel.

## 8. Définition de « fini »

- Chaque dépendance critique a un test de panne au niveau intégration.
- Au moins une expérience de chaos documentée avec hypothèse, condition d'arrêt et résultats.
- Restauration testée avec RTO mesuré ; certificats surveillés.

## 9. Pièges

- Chaos sans observabilité ni condition d'arrêt.
- Commencer en production.
- Considérer une sauvegarde valide parce que le job est vert.
- Sauvegardes accessibles avec les mêmes identifiants que la production.

## 10. Dosage par profil

- **Startup** : pannes simulées en intégration, sauvegardes 3-2-1-1-0 restaurées chaque trimestre, ACME.
- **Scale-up** : + chaos ciblé (Chaos Mesh/Litmus) et Game Days.
- **Régulé** : + exercices DR et ransomware complets, preuves (NIS2, DORA).
