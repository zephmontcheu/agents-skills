# Paliers de maturité (`--palier 1|2|3`)

> Déployer tous les contrôles en même temps surcharge les équipes et produit des défenses superficielles. Les référentiels CIS Controls (IG1 → IG3), OWASP ASVS (L1 → L3), OWASP MASVS (L1 → L2 + R + P) et OWASP SAMM convergent vers une mise en œuvre progressive en trois paliers adaptés au risque métier. Chaque fichier d'axe et de cible se termine par une checklist organisée selon ces trois paliers.

## Sommaire
1. Déterminer le palier d'une application
2. Correspondance avec les référentiels
3. Palier 1 — Socle indispensable dès le lancement
4. Palier 2 — Industrialisation
5. Palier 3 — Haute criticité et résilience avancée
6. Règles d'application pour l'agent
7. Compromis selon la taille de l'organisation

---

## 1. Déterminer le palier d'une application

Si `--palier` n'est pas fourni, l'agent le déduit, l'annonce et justifie en une ligne. Prendre le **plus élevé** des critères qui s'appliquent :

| Critère | Palier 1 | Palier 2 | Palier 3 |
|---|---|---|---|
| Données | Peu sensibles, publiques ou internes | Données personnelles, comptes clients, données B2B confidentielles | Santé, finance, identité, données à grande échelle, secrets d'autres organisations |
| Argent | Aucun flux | Paiements via prestataire, abonnements | Mouvements de fonds, crédit, trading, portefeuilles |
| Exposition | Interne ou faible audience | Service Internet grand public ou SaaS multi-clients | Plateforme critique, infrastructure, très forte audience |
| Réglementation | Aucune spécifique | RGPD, PCI DSS (SAQ), CRA produit « par défaut » | NIS2 entité essentielle, DORA, CRA produit important/critique, santé |
| IA | Pas d'agent ou agent sans outil d'action | Agents avec outils internes | Agents multi-locataires, exécution de code, actions financières |
| Impact d'une compromission | Gênant | Atteinte à la confiance, notification, amendes | Atteinte aux personnes, à la stabilité financière ou à des services essentiels |

Exemples : prototype ou outil interne → 1 ; SaaS B2B en croissance, e-commerce, application métier → 2 ; banque, santé, infrastructure critique, plateforme IA multi-locataire → 3.

Une application commence souvent au palier 1 avec une **trajectoire** vers 2 : l'agent signale ce qui bloquera le passage au palier suivant.

## 2. Correspondance avec les référentiels

| Palier | OWASP ASVS 5.0 | OWASP MASVS (mobile) | CIS Controls v8.1 | SLSA | Équivalent organisationnel |
|---|---|---|---|---|---|
| 1 | L1 (≈ 70 exigences) | L1 | IG1 (hygiène de base) | Build L1 | Startup, petite équipe, MVP |
| 2 | L2 (≈ 253 exigences cumulées) | L2 (+ P) | IG2 | Build L2/L3, Source L3 | SaaS en croissance, e-commerce, apps métier |
| 3 | L3 (≈ 345 exigences cumulées) | L2 + R + P | IG3 | Build L3 + Source renforcé | Finance, santé, infrastructures critiques, IA multi-locataire |

## 3. Palier 1 — Socle indispensable dès le lancement

Objectif : éliminer les causes de compromission les plus fréquentes (identifiants volés, failles connues exploitées, mauvaise configuration, absence de sauvegardes) avec un effort raisonnable.

- **Identité** : authentification déléguée à un IdP éprouvé (OAuth 2.1 + PKCE S256 + OIDC) ; passkeys/FIDO2 imposées aux comptes administrateurs et développeurs ; contrôle d'autorisation par objet (BOLA) dans la couche service serveur ; refus par défaut.
- **Transport et bordure** : TLS 1.3 avec renouvellement ACME automatisé ; en-têtes HTTP essentiels (CSP, HSTS progressif, `nosniff`, `frame-ancestors`) ; périmètre protégé par WAF/anti-DDoS ; aucun port d'administration exposé.
- **Code et chaîne** : SAST, SCA, détection de secrets et scan IaC en portes bloquantes dans la CI/CD ; SBOM (CycloneDX ou SPDX) par version ; correctifs priorisés par CISA KEV puis EPSS.
- **Résilience** : sauvegardes 3-2-1-1-0 avec une copie WORM isolée du domaine de production ; un test de restauration documenté ; fichier `/.well-known/security.txt` publié.
- **Exécution** : conteneurs non root, images minimales, limites de ressources.
- **Données** : chiffrement au repos par défaut, secrets dans un coffre, rien de sensible dans les journaux.

## 4. Palier 2 — Industrialisation

Objectif : rendre la sécurité systématique et vérifiable à chaque évolution, et contenir les compromissions.

- **Conception** : modélisation des menaces (STRIDE + LINDDUN pour les données personnelles) intégrée à chaque évolution d'architecture.
- **Chaîne logicielle** : SLSA Build L2/L3 + Source L3 ; signature Sigstore/Cosign ; vérification des signatures à l'admission.
- **Bordure et API** : plateforme WAAP consciente des schémas API/GraphQL ; anti-bot sur les flux sensibles ; ZTNA pour les accès distants et prestataires.
- **Données** : chiffrement par enveloppe (KMS/HSM) ; mTLS interne ; inventaire des certificats prêt pour 100 puis 47 jours ; TLS hybride post-quantique en bordure.
- **Exécution** : politiques d'admission Kubernetes en profil Restricted (Kyverno ou OPA Gatekeeper) ; surveillance eBPF (Falco/Tetragon).
- **Mobile** : biométrie liée au Keystore/Keychain matériel ; vérification Play Integrity / App Attest côté serveur.
- **Desktop** : signature en HSM et notarisation ; mises à jour signées.
- **Paiement** : surveillance automatisée PCI DSS 6.4.3 / 11.6.1 des pages de paiement.
- **Détection et gouvernance** : pentest annuel (et après changement majeur) ; journaux tamper-evident consolidés dans un XDR/SIEM ; procédure de notification CRA 24 h / 72 h opérationnelle (et NIS2/RGPD selon le cas) ; responsables et champions sécurité, registre des risques.

## 5. Palier 3 — Haute criticité et résilience avancée

Objectif : résister à des adversaires déterminés et à des compromissions internes, et prouver cette résistance.

- **Code** : langages sûrs en mémoire (Rust/Go) pour les nouveaux parseurs et composants exposés ; fuzzing continu.
- **Isolation** : charges non fiables et agents IA dans des microVM matérielles (Firecracker / Kata) ; enclaves Confidential Computing (TDX / SEV-SNP / Nitro) pour les traitements les plus sensibles ; blocage synchrone dans le noyau via Tetragon après validation en observation.
- **Identité** : autorisation fine multi-locataire et agentique externalisée (ReBAC via OpenFGA ou SpiceDB) ; identités dédiées par agent IA ; jetons liés par DPoP/mTLS ; accès juste-à-temps à la production.
- **Cryptographie** : programme post-quantique (inventaire CBOM, TLS hybride X25519MLKEM768 généralisé, plan de remplacement PKI/HSM avant 2030).
- **Détection et validation** : cycle continu BAS + purple team + red team / TLPT alimentant un SOC assisté par IA sous supervision humaine ; préparation forensique complète.

## 6. Règles d'application pour l'agent

1. **Un palier inclut les précédents.** Au palier 2, les écarts de palier 1 sont traités **en premier** : une CSP parfaite ne compense pas des sauvegardes absentes.
2. Pour chaque axe et cible sélectionnés, appliquer les sections « Checklist par palier » jusqu'au palier visé.
3. Dans un rapport, classer chaque écart par **palier requis** puis par **gravité** ; indiquer pour chaque recommandation le palier qui l'exige.
4. Ne pas recommander un contrôle de palier 3 à une application de palier 1 sans le signaler comme « optionnel / trajectoire » : c'est le meilleur moyen de faire ignorer les recommandations essentielles.
5. Quand une réglementation s'applique (`--conformite`), ses exigences s'ajoutent quel que soit le palier (ex. PCI DSS 6.4.3 est obligatoire même pour une petite boutique).

## 7. Compromis selon la taille de l'organisation

| Organisation | Faire en priorité | Éviter |
|---|---|---|
| Startup / indépendant | Services managés (IdP, base, CDN/WAF, KMS), passkeys, CI avec portes de base, sauvegardes immuables, security.txt | Construire un SOC, outils lourds sans personne pour les exploiter, crypto maison |
| PME / scale-up | ASVS L2, modélisation des menaces, WAAP, Kubernetes Restricted, MDR (détection managée), pentest annuel, champions | Empiler des outils sans propriétaire ni processus de triage |
| Grande organisation | Palier 3 sur les actifs critiques, SOC 24/7, red team/TLPT, ReBAC, PQC, confidential computing | Conformité purement déclarative, silos entre équipes produit et sécurité |

Rappels sur l'expérience utilisateur : les passkeys améliorent à la fois la sécurité et le taux de réussite de connexion ; les frictions (challenges, step-up, déconnexions) se réservent aux actions à risque ; un contrôle client trop strict (RASP, détection de root) crée des faux positifs chez des utilisateurs légitimes.
