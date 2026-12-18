# Axe 5 — Exécution et isolation

> Objectif : partir du principe que du code finira par être compromis (faille zero-day, dépendance piégée, code généré par IA, plugin) et faire en sorte que ce processus compromis ne puisse presque rien : ni lire ce qui ne le concerne pas, ni s'échapper vers l'hôte, ni rester invisible.
> Actifs concernés : serveurs, conteneurs et Kubernetes, fonctions serverless, logiciels desktop, bacs à sable d'exécution de code (agents IA).
> Risques couverts : évasion de conteneur, escalade de privilèges, mouvement latéral depuis un pod, persistance, minage, exécution de code non fiable, exploitation zero-day non détectée, hyperviseur ou administrateur cloud indiscret.
> Correspondances : OWASP A02 (configuration) · CIS Benchmarks (Linux, Docker, Kubernetes) · Kubernetes Pod Security Standards · NIST SP 800-190 (conteneurs) · CISA ZTMM pilier Applications/Workloads.

## Sommaire
1. Principes
2. Durcissement de l'hôte
3. Bac à sable au niveau du processus (Linux, macOS, Windows)
4. Images de conteneurs
5. Exécution des conteneurs (securityContext)
6. Kubernetes : PSS, admission par politiques, RBAC, secrets
7. Isolation renforcée : gVisor, Kata Containers, Firecracker
8. Détection et blocage à l'exécution par eBPF
9. Confidential Computing
10. Serverless et services managés
11. Posture cloud-native (CNAPP)
12. Vérification
13. Pièges fréquents
14. Checklist par palier

---

## 1. Principes

- **Postulat de compromission** : chaque composant est conçu comme s'il allait être pris ; la question est « que peut faire l'attaquant depuis ici ? ».
- **Moindre privilège à l'exécution** : utilisateur non root, aucune capacité Linux superflue, système de fichiers en lecture seule, appels système filtrés, réseau sortant fermé (axe 1).
- **Immutabilité** : on ne patche pas un conteneur ou un serveur en production, on reconstruit l'image et on redéploie. Toute modification manuelle est une dérive détectée.
- **Le niveau d'isolation suit le niveau de confiance du code** : votre code revu → conteneur durci ; code de tiers multi-locataire, code généré par un LLM, plugins → microVM.
- **Observer avant de bloquer** : toute politique d'exécution (admission, seccomp, eBPF) passe par un mode audit/observation avant le blocage.

## 2. Durcissement de l'hôte

À faire :
- OS minimal et maintenu (distribution serveur minimale, Bottlerocket / Flatcar / Talos pour les nœuds Kubernetes, images « golden » reconstruites régulièrement).
- Appliquer le **CIS Benchmark** correspondant (outils : OpenSCAP, Lynis, kube-bench pour Kubernetes), en adaptant les écarts justifiés.
- Correctifs automatiques de sécurité (unattended-upgrades) ou remplacement régulier des nœuds.
- SSH : pas d'accès root, authentification par clé ou certificats SSH de courte durée, pas de mot de passe ; mieux, pas de SSH du tout (session manager, axe 1).
- Modules de sécurité obligatoires actifs : SELinux en `enforcing` ou AppArmor avec profils.
- Paramètres noyau : `kernel.unprivileged_bpf_disabled=1`, `kernel.kptr_restrict=2`, `kernel.dmesg_restrict=1`, `fs.protected_symlinks=1`, `fs.protected_hardlinks=1`, `net.ipv4.conf.all.rp_filter=1`, désactiver les modules inutiles.
- Démon Docker jamais exposé en TCP ; socket `/var/run/docker.sock` jamais monté dans un conteneur applicatif (équivaut à root sur l'hôte).

## 3. Bac à sable au niveau du processus (Linux, macOS, Windows)

But : qu'une faille mémoire ou logique dans un service ou un logiciel ne compromette pas la machine.

**Linux — services systemd** : la façon la plus rapide de confiner un service existant.

```ini
# /etc/systemd/system/mon-api.service.d/durcissement.conf
[Service]
DynamicUser=yes
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
PrivateDevices=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectKernelLogs=yes
ProtectControlGroups=yes
ProtectClock=yes
ProtectHostname=yes
RestrictNamespaces=yes
RestrictRealtime=yes
RestrictSUIDSGID=yes
LockPersonality=yes
MemoryDenyWriteExecute=yes          # retirer pour les runtimes JIT (JVM, Node, .NET) si incompatibles
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
SystemCallArchitectures=native
SystemCallFilter=@system-service
SystemCallFilter=~@privileged @resources @mount @debug @cpu-emulation @obsolete
CapabilityBoundingSet=
AmbientCapabilities=
ReadWritePaths=/var/lib/mon-api
UMask=0077
```

Mesurer avec `systemd-analyze security mon-api.service` (viser un score « OK » ou mieux) et tester le service après chaque directive.

**Linux — dans le code** (logiciels qui traitent des entrées non fiables) :
- **seccomp-bpf** : filtrer les appels système au strict nécessaire après l'initialisation (libseccomp, `prctl(PR_SET_NO_NEW_PRIVS)`).
- **Landlock** : restreindre l'accès au système de fichiers sans privilège (ex. lecture seule sur un répertoire de données, aucune écriture ailleurs) ; disponible depuis Linux 5.13, droits réseau TCP depuis 6.7.
- **Namespaces** (PID, réseau, montage, utilisateur) et **cgroups v2** (limites CPU, mémoire, nombre de processus).
- Attention : seccomp et Landlock ne confinent pas par défaut l'accès aux **sockets Unix** privilégiés déjà accessibles (ex. démon Docker, D-Bus système) ; les bloquer explicitement (namespace de montage, permissions, Landlock « scoped » sur les noyaux récents).
- Architecture multi-processus : séparer le processus qui parse les entrées non fiables (sans privilège, sans réseau) du processus qui détient les secrets.

**macOS** : App Sandbox (obligatoire sur le Mac App Store) avec des entitlements minimaux ; profils Seatbelt (`sandbox-exec`, déprécié mais utilisé) pour confiner dynamiquement des sous-processus ; Hardened Runtime.

**Windows** : AppContainer et Less Privileged AppContainer, Job Objects (limites et interdiction de créer des processus), jetons restreints, niveaux d'intégrité bas, **politiques d'atténuation de processus** (`SetProcessMitigationPolicy` : CFG, ACG/`ProhibitDynamicCode`, CIG/signature des modules, désactivation des appels Win32k pour les processus de rendu).

Détails d'implémentation pour les logiciels distribués : `cibles/desktop.md`.

## 4. Images de conteneurs

À faire :
- **Images minimales** : distroless (gcr.io/distroless, Chainguard/Wolfi), `scratch` pour les binaires statiques ; pas de shell, pas de gestionnaire de paquets, pas d'outils réseau en production.
- **Multi-étapes** : compiler dans une image de build, copier uniquement l'artefact.
- **Utilisateur non root** explicite (UID numérique, pour que Kubernetes puisse vérifier `runAsNonRoot`).
- **Épinglage par digest** de l'image de base ; reconstruction régulière (au moins hebdomadaire et à chaque correctif critique).
- **Aucun secret** dans les couches (BuildKit `--mount=type=secret`).
- Scan de l'image en CI (Trivy, Grype) avec porte bloquante sur KEV/critiques corrigeables ; signature et SBOM (axe 4).

```dockerfile
# syntax=docker/dockerfile:1
FROM golang:1.24@sha256:<digest> AS build
WORKDIR /src
COPY go.mod go.sum ./
RUN --mount=type=cache,target=/go/pkg/mod go mod download
COPY . .
RUN CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o /out/api ./cmd/api

FROM gcr.io/distroless/static-debian12:nonroot@sha256:<digest>
COPY --from=build /out/api /api
USER 65532:65532
EXPOSE 8080
ENTRYPOINT ["/api"]
```

## 5. Exécution des conteneurs (securityContext)

Gabarit « Restricted » à appliquer à tous les pods applicatifs :

```yaml
apiVersion: apps/v1
kind: Deployment
metadata: { name: api }
spec:
  template:
    spec:
      automountServiceAccountToken: false        # sauf si le pod parle à l'API Kubernetes
      securityContext:
        runAsNonRoot: true
        runAsUser: 65532
        runAsGroup: 65532
        fsGroup: 65532
        seccompProfile: { type: RuntimeDefault }
      containers:
      - name: api
        image: ghcr.io/mon-org/api@sha256:<digest>
        securityContext:
          allowPrivilegeEscalation: false
          readOnlyRootFilesystem: true
          privileged: false
          capabilities: { drop: ["ALL"] }
        resources:
          requests: { cpu: "100m", memory: "128Mi" }
          limits:   { memory: "256Mi" }
        volumeMounts:
        - { name: tmp, mountPath: /tmp }
      volumes:
      - { name: tmp, emptyDir: { sizeLimit: 64Mi } }
```

Interdits en production (sauf composant d'infrastructure explicitement justifié) : `privileged: true`, `hostNetwork`, `hostPID`, `hostIPC`, volumes `hostPath`, capacités `SYS_ADMIN`/`NET_ADMIN`/`SYS_PTRACE`, montage du socket du runtime.

## 6. Kubernetes : PSS, admission par politiques, RBAC, secrets

**Pod Security Standards** : trois profils cumulatifs — Privileged, Baseline, **Restricted** (cible en production). Le contrôleur intégré Pod Security Admission s'active par label de namespace :

```yaml
apiVersion: v1
kind: Namespace
metadata:
  name: paiement
  labels:
    pod-security.kubernetes.io/enforce: restricted
    pod-security.kubernetes.io/enforce-version: latest
    pod-security.kubernetes.io/warn: restricted
    pod-security.kubernetes.io/audit: restricted
```

Il ne couvre que les Pods : pour le reste (signatures d'images, registres autorisés, labels obligatoires, Ingress, ressources), déployer un **contrôleur d'admission par politiques** :
- **Kyverno** : politiques YAML natives Kubernetes (valider, muter, générer, vérifier les signatures d'images) ; idéal pour les équipes centrées Kubernetes.
- **OPA Gatekeeper** : politiques Rego, plus exigeant mais réutilisable hors Kubernetes (Terraform, Envoy, API).
- Kubernetes natif : ValidatingAdmissionPolicy (CEL) pour des règles simples sans composant externe.

Exemple Kyverno — n'admettre que des images signées par le pipeline (selon la version de Kyverno, le champ d'action s'écrit `validationFailureAction` au niveau `spec` ou `failureAction` par règle) :

```yaml
apiVersion: kyverno.io/v1
kind: ClusterPolicy
metadata: { name: images-signees }
spec:
  validationFailureAction: Audit          # passer à Enforce après la période d'observation
  webhookTimeoutSeconds: 30
  rules:
  - name: verifier-signature
    match: { any: [ { resources: { kinds: [Pod] } } ] }
    verifyImages:
    - imageReferences: ["ghcr.io/mon-org/*"]
      mutateDigest: true
      attestors:
      - entries:
        - keyless:
            subject: "https://github.com/mon-org/*/.github/workflows/release.yml@refs/heads/main"
            issuer: "https://token.actions.githubusercontent.com"
            rekor: { url: "https://rekor.sigstore.dev" }
```

Règles d'exploitation : politiques testées en **mode audit** avant blocage ; contrôleur en **haute disponibilité** (sinon une panne bloque tous les déploiements ou, selon `failurePolicy`, laisse tout passer) ; exclusions limitées aux namespaces système.

**RBAC Kubernetes** : aucune application avec `cluster-admin` ; un ServiceAccount par application, droits limités à son namespace ; interdire `create pods/exec`, `secrets` en lecture, `escalate`, `bind`, `impersonate` hors administrateurs ; outil d'analyse : `kubectl auth can-i --list --as=system:serviceaccount:ns:sa`, rbac-tool, KubiScan.

**Plan de contrôle** : API server non exposé publiquement (endpoint privé ou liste d'IP), authentification OIDC des humains, audit logs activés et envoyés au SIEM, etcd chiffré au repos via **KMS provider**, kubelet avec authentification/autorisation (pas d'accès anonyme).

**Secrets** : chiffrement au repos avec KMS, synchronisation depuis un coffre externe (External Secrets Operator, Secrets Store CSI Driver) ; montés en fichiers plutôt qu'en variables d'environnement (moins de fuites dans les dumps et journaux).

## 7. Isolation renforcée : gVisor, Kata Containers, Firecracker

Un conteneur standard (`runc`) partage le noyau de l'hôte : une faille noyau expose tous les locataires du nœud. Pour du code non fiable (multi-locataire hostile, serverless, exécution de code produit par un LLM, plugins utilisateurs), choisir un moteur d'isolation plus fort.

| Moteur | Principe | Intégration | Forces | Limites |
|---|---|---|---|---|
| gVisor | Noyau en espace utilisateur (Go) qui intercepte les appels système | `runtimeClassName: gvisor`, sans KVM | Simple à adopter dans Kubernetes | ~70–80 % des appels système implémentés, pénalité I/O et réseau notable |
| Firecracker | MicroVM KVM minimale (Rust), jailer filtré par seccomp | Orchestration dédiée (ou via Kata) | Vraie frontière matérielle, démarrage rapide, référence serverless et bacs à sable d'agents IA | Nécessite KVM, orchestration à construire |
| Kata Containers | Runtime OCI qui lance chaque pod dans une VM légère (Firecracker, Cloud Hypervisor, QEMU) | `runtimeClassName: kata` | Compatibilité Linux quasi complète, confidential computing possible | Surcoût mémoire par pod, KVM requis |

```yaml
apiVersion: node.k8s.io/v1
kind: RuntimeClass
metadata: { name: gvisor }
handler: runsc
---
# dans le pod qui exécute du code non fiable
spec:
  runtimeClassName: gvisor
```

Aucune barrière n'est absolue (gVisor comme Firecracker ont eu des avis de sécurité de sévérité élevée) : mettre à jour le runtime avec la même discipline que le noyau, et cumuler avec réseau sortant fermé, absence de secrets et ressources bornées dans le bac à sable.

## 8. Détection et blocage à l'exécution par eBPF

eBPF observe et agit dans le noyau (exécutions, appels système, accès fichiers y compris via io_uring, connexions, changements de privilèges) sans module noyau ni modification de l'application.

| Brique | Rôle | Mode d'action | Surcoût indicatif |
|---|---|---|---|
| Falco | Détection par règles, très mature | Alerte après l'événement (espace utilisateur) | Faible à 5–10 % selon volume et règles |
| Tetragon | Observabilité et application dans le noyau (LSM BPF / kprobes) | Peut tuer un processus **avant** la fin de l'action illicite | Annoncé < 1 % |
| Cilium + Hubble | Réseau, politiques L3–L7, observabilité des flux | Application réseau | Faible |

Exemple de règle Falco :

```yaml
- rule: Shell interactif dans un conteneur
  desc: Un shell avec terminal est lancé dans un conteneur applicatif
  condition: spawned_process and container and proc.name in (bash, sh, zsh, ash) and proc.tty != 0
  output: "Shell interactif (user=%user.name conteneur=%container.name image=%container.image.repository cmd=%proc.cmdline)"
  priority: WARNING
  tags: [container, mitre_execution]
```

Exemple de politique Tetragon (à déployer d'abord **sans** l'action `Sigkill` pour observer) :

```yaml
apiVersion: cilium.io/v1alpha1
kind: TracingPolicy
metadata: { name: proteger-fichiers-sensibles }
spec:
  kprobes:
  - call: "security_file_permission"
    syscall: false
    args:
    - { index: 0, type: "file" }
    - { index: 1, type: "int" }
    selectors:
    - matchArgs:
      - { index: 0, operator: "Prefix", values: ["/etc/shadow", "/root/.ssh/"] }
      matchActions:
      - action: Sigkill
```

Détections prioritaires à mettre en place : shell dans un conteneur, écriture dans des répertoires binaires, lecture de secrets/jetons de ServiceAccount par un processus inattendu, connexion sortante vers une destination inconnue, chargement de module noyau, `ptrace`, mineurs de cryptomonnaie, modification de `/etc/passwd`, exécution depuis `/tmp` ou `/dev/shm`.

Les agents eBPF ont des privilèges noyau : les protéger fortement (namespace dédié, RBAC strict, images signées, mises à jour).

## 9. Confidential Computing

Pour protéger un traitement critique contre l'hyperviseur, l'opérateur cloud ou un administrateur privilégié, chiffrer les données **en cours d'utilisation** dans un environnement d'exécution de confiance (TEE) : AMD SEV-SNP, Intel TDX (VM) ou SGX (enclave par processus), AWS Nitro Enclaves, IBM Secure Execution, ARM CCA.

À faire si pertinent (palier 3, données très sensibles, multi-parties) :
- Vérifier l'**attestation** distante du TEE avant de lui libérer des clés (le KMS ne délivre la clé qu'à une mesure attendue).
- Réduire la base de confiance (TCB) : code minimal dans l'enclave.
- Tenir compte des attaques par canaux auxiliaires et des correctifs de microcode.

## 10. Serverless et services managés

À faire :
- Un rôle IAM **par fonction**, limité aux ressources exactes.
- Délais d'exécution courts, mémoire et concurrence maximales bornées (contre l'épuisement et l'explosion de facture).
- Secrets via le gestionnaire de secrets avec cache, pas en variables d'environnement en clair dans la console.
- Déclencheurs authentifiés (pas d'URL de fonction publique sans auth), validation d'entrée comme pour toute API.
- Dépendances et couches scannées comme les images.

## 11. Posture cloud-native (CNAPP)

Regrouper sous une démarche CNAPP :
- **CSPM** : configuration du cloud (stockage public, chiffrement, journaux, réseaux ouverts) — Prowler, ScoutSuite, outils natifs.
- **CIEM** : droits IAM effectifs et inutilisés.
- **DSPM** : où sont les données sensibles et qui y accède.
- **CWPP** : protection des workloads (vulnérabilités des images en cours d'exécution, détection runtime).
- **Dérive IaC** : comparer l'état réel à l'IaC et alerter sur toute modification manuelle.

## 12. Vérification

| Contrôle | Comment vérifier |
|---|---|
| Pods conformes Restricted | `kubectl label --dry-run=server --overwrite ns <ns> pod-security.kubernetes.io/enforce=restricted` → aucun avertissement |
| Pas de root | `kubectl get pods -A -o jsonpath='{..securityContext.runAsNonRoot}'` ; dans le conteneur, `id` ≠ 0 |
| Images signées imposées | Déployer une image non signée dans un namespace de test → refusée |
| Benchmarks | `kube-bench`, `docker-bench-security`, `lynis audit system` |
| Service systemd confiné | `systemd-analyze security <unit>` |
| eBPF | Lancer `sh` dans un conteneur de test → alerte Falco/Tetragon reçue dans le SIEM |
| Isolation forte | `kubectl get pod <p> -o jsonpath='{.spec.runtimeClassName}'` pour les bacs à sable |
| RBAC | `kubectl auth can-i --list --as=system:serviceaccount:<ns>:<sa>` |

## 13. Pièges fréquents

- Socket Docker monté dans un conteneur « pour les métriques ».
- `readOnlyRootFilesystem` refusé parce que l'application écrit dans `/tmp` : monter un `emptyDir` au lieu d'abandonner.
- Politique d'admission passée en blocage sans période d'audit, contrôleur unique non redondant.
- Exécuter le code généré par un LLM dans le même conteneur que l'application, ou dans un conteneur `runc` avec accès réseau.
- Agents de sécurité eBPF eux-mêmes déployés avec des images non signées et un RBAC large.
- `MemoryDenyWriteExecute` laissé sur un runtime JIT, service cassé, puis tout le durcissement retiré.
- Jetons de ServiceAccount montés partout alors que 90 % des pods ne parlent jamais à l'API Kubernetes.

## 14. Checklist par palier

**Palier 1 — socle**
- [ ] Images minimales, non root, épinglées par digest, scannées en CI
- [ ] securityContext Restricted sur les pods applicatifs ; aucun `privileged`/`hostPath`/socket Docker
- [ ] Limites de ressources sur tous les workloads
- [ ] API Kubernetes non publique ; RBAC par application ; jetons de ServiceAccount non montés par défaut
- [ ] Hôtes durcis selon CIS, correctifs automatiques, pas d'accès SSH root

**Palier 2 — industrialisation**
- [ ] PSS `enforce: restricted` sur tous les namespaces applicatifs
- [ ] Kyverno ou OPA Gatekeeper en HA : signatures d'images, registres autorisés, labels obligatoires
- [ ] Surveillance eBPF (Falco ou Tetragon en observation) branchée sur le SIEM
- [ ] Secrets Kubernetes chiffrés via KMS et synchronisés depuis un coffre
- [ ] CSPM/CIEM en continu, détection de dérive IaC
- [ ] Services systemd et logiciels confinés (systemd, seccomp, Landlock)

**Palier 3 — haute criticité**
- [ ] Code non fiable et agents IA exécutés en microVM (Firecracker/Kata) sans réseau par défaut
- [ ] Blocage synchrone Tetragon activé après validation en observation
- [ ] Confidential Computing (TDX/SEV-SNP/Nitro) avec attestation pour les traitements les plus sensibles
- [ ] Nœuds immuables (OS minimal en lecture seule), remplacement plutôt que correction

Voir aussi : axe 1 (NetworkPolicy, egress), axe 4 (signature d'images, SBOM), axe 7 (alertes et réponse), `cibles/desktop.md` (sandboxing des logiciels distribués), `cibles/ia.md` (bacs à sable d'agents).
