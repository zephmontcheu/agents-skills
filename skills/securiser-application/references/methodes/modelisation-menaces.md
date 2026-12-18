# Méthode — Modélisation des menaces (STRIDE, PASTA, LINDDUN)

> Utilisée par : `--mode concevoir` (systématiquement), `--mode audit` (pour orienter la recherche de failles), axe 4 §1. Objectif : éliminer les failles d'architecture **avant** l'implémentation en traduisant les risques en exigences vérifiables. C'est la méthode la moins coûteuse de toutes.

## Sommaire
1. Quelle méthode choisir
2. Étape 1 — Décrire le système (DFD et frontières de confiance)
3. Étape 2 — Identifier les menaces avec STRIDE
4. Étape 3 — Vie privée avec LINDDUN
5. Étape 4 — Prioriser par l'impact métier (inspiré de PASTA)
6. Étape 5 — Transformer en exigences et en tests
7. Menaces spécifiques aux agents IA
8. Garder le modèle vivant
9. Gabarit de livrable

---

## 1. Quelle méthode choisir

| Méthode | Question centrale | Unité d'analyse | Force | Quand |
|---|---|---|---|---|
| **STRIDE** (Microsoft) | Que peut-il mal tourner techniquement dans cette conception ? | Chaque élément du DFD (processus, flux, stockage, entité externe) | Rapide (quelques heures), reproductible, facile à documenter | **Par défaut** sur chaque nouvelle fonctionnalité qui touche une frontière de confiance |
| **PASTA** (7 étapes) | Quelles attaques importent pour le métier et comment se dérouleraient-elles ? | Objectifs métier, surface technique, simulation d'attaque | Relie les scénarios techniques à l'impact métier | Systèmes critiques ou très réglementés ; emprunter son cadrage d'impact dès le début |
| **LINDDUN** | Comment ce système peut-il porter atteinte à la vie privée ? | Flux de données personnelles et personnes concernées | Trouve ce que STRIDE ignore (collecte licite mais détournable ou corrélable) | **Dès que des données personnelles circulent** ; alimente l'AIPD RGPD |

Combinaison recommandée : STRIDE partout + LINDDUN si données personnelles + cadrage d'impact PASTA pour classer.

## 2. Étape 1 — Décrire le système (DFD et frontières de confiance)

À partir du code, de l'infrastructure (IaC, manifests) et de la documentation, produire un **diagramme de flux de données** avec :
- **Entités externes** : utilisateurs (par rôle), administrateurs, systèmes partenaires, fournisseurs (IdP, paiement, LLM), attaquant anonyme sur Internet.
- **Processus** : services, fonctions, workers, agents IA, pipeline CI/CD.
- **Stockages** : bases, caches, files, stockages objet, index vectoriels, journaux, sauvegardes, coffres.
- **Flux** : protocole, authentification, données transportées (classifiées).
- **Frontières de confiance** : Internet ↔ bordure, bordure ↔ services, service ↔ base, tenant ↔ tenant, application ↔ fournisseur, code de confiance ↔ code/contenu non fiable (LLM, plugins, fichiers utilisateurs), utilisateur ↔ administrateur.

Diagramme en Mermaid (versionnable avec le code) :

```mermaid
flowchart LR
  subgraph Internet
    U[Utilisateur]:::ext
    A[Attaquant]:::ext
  end
  subgraph Bordure["Frontière : bordure"]
    CDN[CDN / WAF]
  end
  subgraph App["Frontière : services"]
    BFF[BFF web]
    API[API commandes]
    W[Worker paiements]
  end
  subgraph Donnees["Frontière : données"]
    DB[(PostgreSQL)]
    Q[(File)]
  end
  PSP[Prestataire de paiement]:::ext
  U -- HTTPS + cookie de session --> CDN --> BFF -- jeton OAuth --> API
  API -- SQL TLS --> DB
  API -- message --> Q --> W -- API mTLS --> PSP
  classDef ext fill:#eee,stroke:#999
```

## 3. Étape 2 — Identifier les menaces avec STRIDE

Pour chaque élément du DFD, parcourir les catégories applicables :

| Catégorie | Propriété violée | S'applique à | Questions types | Contrôles typiques (axe) |
|---|---|---|---|---|
| **S**poofing (usurpation) | Authentification | Entités, processus | Qui peut se faire passer pour un utilisateur, un service, un webhook ? | Passkeys, OAuth, mTLS, signature de webhooks (3) |
| **T**ampering (altération) | Intégrité | Flux, stockages, processus | Qui peut modifier une donnée en transit, en base, un artefact, une configuration ? | TLS, signatures, contrôle d'accès en écriture, SLSA (4, 6) |
| **R**epudiation (répudiation) | Non-répudiation | Entités, processus | Une action sensible peut-elle être niée faute de trace ? | Journaux d'audit inviolables (7) |
| **I**nformation disclosure (divulgation) | Confidentialité | Flux, stockages, processus | Qui peut lire des données d'un autre (BOLA, journaux, erreurs, caches) ? | Autorisation par objet, chiffrement, DTO (3, 6) |
| **D**enial of service | Disponibilité | Processus, flux, stockages | Qu'est-ce qui coûte cher et peut être appelé en masse ? | Débit, quotas, délais, anti-DDoS (1, 5) |
| **E**levation of privilege | Autorisation | Processus | Comment un utilisateur devient-il admin, un pod devient-il l'hôte ? | Refus par défaut, BFLA, sandbox, moindre privilège (3, 5) |

Pour chaque menace retenue, noter : identifiant (`M-01`), élément concerné, scénario concret en une phrase, catégorie STRIDE, contrôle existant (avec preuve dans le code), écart, contrôle proposé, axe.

Sources d'inspiration pour les scénarios : OWASP Top 10:2025, OWASP API Top 10, MASVS/MASWE, OWASP LLM/Agentic, CWE Top 25, MITRE ATT&CK et CAPEC, « abuse cases » métier (fraude, contournement de quotas, détournement de parrainage).

## 4. Étape 3 — Vie privée avec LINDDUN

Pour chaque flux et stockage de **données personnelles** :

| Catégorie | Menace | Exemples de contre-mesures |
|---|---|---|
| **L**inking (liaison) | Relier des données ou actions à la même personne entre contextes | Identifiants distincts par contexte, pseudonymes, agrégation |
| **I**dentifying (identification) | Ré-identifier une personne à partir de données censées être anonymes | Anonymisation robuste, confidentialité différentielle, minimisation |
| **N**on-repudiation (non-répudiation) | La personne ne peut pas nier une action alors qu'elle devrait pouvoir (ex. signalement anonyme) | Conceptions sans traçabilité individuelle quand c'est légitime |
| **D**etecting (détection) | Déduire l'existence d'une donnée ou d'une relation (ex. « cet e-mail a un compte ») | Réponses uniformes, contrôle des canaux auxiliaires |
| **D**ata disclosure (divulgation) | Collecte, conservation ou partage excessifs | Minimisation, durées, chiffrement, contrôle d'accès |
| **U**nawareness (méconnaissance) | La personne ignore ce qui est fait de ses données ou ne peut pas agir | Information, tableaux de bord, consentement, droits |
| **N**on-compliance (non-conformité) | Écart au RGPD et aux politiques | AIPD, registre, revues |

Résultat : alimente l'AIPD (`conformite/rgpd.md` §7).

## 5. Étape 4 — Prioriser par l'impact métier (inspiré de PASTA)

1. **Objectifs métier et actifs critiques** : qu'est-ce qui ne doit absolument pas arriver ? (fuite de la base clients, virement frauduleux, indisponibilité au pic de ventes, compromission de la chaîne de mise à jour qui touche tous les clients).
2. **Acteurs de la menace réalistes** : fraudeurs opportunistes, concurrents qui aspirent les données, rançongiciel, initié, attaquant étatique (rarement pertinent pour une PME).
3. **Scénarios d'attaque** bout en bout : enchaîner les menaces STRIDE en chemins (ex. XSS → vol de session admin → export de la base).
4. **Note de risque** : vraisemblance (exposition, facilité, motivation) × impact (données, argent, réglementation, réputation) sur 3 niveaux (faible / moyen / élevé), ou CVSS/OWASP Risk Rating si le contexte l'exige.
5. Traiter d'abord les scénarios « élevé », puis ce qui casse plusieurs chemins à la fois (souvent : autorisation centralisée, MFA résistante au phishing, egress fermé).

## 6. Étape 5 — Transformer en exigences et en tests

Chaque menace retenue produit au moins une **exigence vérifiable** :

| Menace | Exigence | Vérification |
|---|---|---|
| M-03 : un client lit la commande d'un autre en changeant l'identifiant | Toute lecture de commande est filtrée par `tenant_id` et propriétaire dans le dépôt | Test d'intégration à deux comptes en CI |
| M-07 : webhook de paiement forgé | Signature HMAC + horodatage ≤ 5 min + idempotence | Test unitaire : signature invalide → 401 |
| M-11 : export massif par un compte compromis | Limite d'export + step-up + alerte | Test de débit + règle SIEM |

Les exigences peuvent référencer ASVS 5.0 (ex. V8 pour l'autorisation) — voir `referentiels.md`.

## 7. Menaces spécifiques aux agents IA

En plus de STRIDE, pour chaque agent ou composant LLM :
- Quelles **entrées non fiables** atteignent le contexte (documents, web, e-mails, résultats d'outils, mémoire) ?
- Quelles **données privées** sont accessibles ?
- Quels **canaux de sortie** existent (HTTP, e-mail, rendu d'images, écriture partagée) ? → la triade létale est-elle réunie ?
- Quels **outils** ont un effet externe ou irréversible ? Sous quelle identité ? Avec quelle confirmation ?
- Que se passe-t-il si l'agent boucle, si sa mémoire est empoisonnée, si un serveur MCP change ses outils ?
Référentiels : OWASP LLM Top 10, OWASP Agentic (ASI01–ASI10), MITRE ATLAS. Contrôles : `cibles/ia.md`.

## 8. Garder le modèle vivant

L'écueil majeur : un modèle figé au démarrage puis déconnecté de la réalité, qui crée une fausse confiance.
- Stocker le modèle dans le dépôt (`docs/securite/modele-menaces.md` + diagramme Mermaid), à côté du code.
- **Déclencheurs de révision** automatiques : modification d'une frontière de confiance, nouveau flux de données sensibles, nouvelle intégration externe, nouveau rôle, nouvel outil d'agent, changement d'IdP ou de stockage. Une case « impact sur le modèle de menaces ? » dans le gabarit de PR, et un CODEOWNER sécurité sur les fichiers d'infrastructure et d'authentification.
- Revue complète annuelle, et avant chaque pentest (le modèle oriente le pentest).

## 9. Gabarit de livrable

```markdown
# Modèle de menaces — <système> — v<N> — <date>
## Périmètre et hypothèses
## Diagramme de flux de données (Mermaid) et frontières de confiance
## Actifs et objectifs de sécurité (ce qui ne doit pas arriver)
## Menaces
| ID | Élément | Scénario | STRIDE/LINDDUN | Contrôle existant (preuve) | Écart | Risque | Contrôle proposé | Axe | Palier |
## Scénarios d'attaque prioritaires (chemins bout en bout)
## Exigences et tests dérivés
## Risques acceptés (qui, pourquoi, jusqu'à quand)
## Déclencheurs de révision
```
