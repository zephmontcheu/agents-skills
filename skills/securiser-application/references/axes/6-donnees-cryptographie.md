# Axe 6 — Données et cryptographie

> Objectif : que les données soient illisibles et inaltérables pour quiconque n'est pas autorisé — sur le réseau, sur disque, dans les sauvegardes, dans les journaux — et que les clés soient mieux protégées que les données elles-mêmes, avec une cryptographie capable d'évoluer (certificats à 47 jours, post-quantique).
> Actifs concernés : bases de données, stockages objet, flux réseau, clés et secrets, sauvegardes, traitements cloud sensibles.
> Risques couverts : interception, vol de base ou de sauvegarde, administrateur indiscret, fuite par journaux, cryptographie faible ou maison, clés exposées, certificat expiré (panne), collecte aujourd'hui pour déchiffrement quantique demain.
> Correspondances : OWASP A04 (défaillances cryptographiques) · ASVS 5.0 V11 (Cryptographie), V12 (Communications), V14 (Protection des données) · MASVS-CRYPTO, MASVS-STORAGE · RGPD art. 25 et 32 · PCI DSS exigences 3 et 4 · NIST IR 8547 (transition PQC).

## Sommaire
1. Connaître ses données : inventaire, classification, minimisation
2. Chiffrement en transit (TLS 1.3, mTLS)
3. Certificats : automatisation ACME et calendrier 200 → 100 → 47 jours
4. Chiffrement au repos : disque, base, champ, application
5. Chiffrement par enveloppe avec KMS/HSM
6. Choisir les algorithmes
7. Secrets applicatifs (coffre-fort)
8. Tokenisation, pseudonymisation, anonymisation
9. Fuites hors stockage principal : journaux, URL, caches, environnements de test
10. Transition post-quantique
11. Vérification
12. Pièges fréquents
13. Checklist par palier

---

## 1. Connaître ses données : inventaire, classification, minimisation

On ne protège bien que ce qu'on a localisé.

À faire :
- Inventorier les données par catégorie : identifiants d'authentification, données personnelles (et sensibles au sens RGPD art. 9 : santé, opinions…), données de carte (PCI), secrets métier, données de clients B2B.
- Classifier en 3–4 niveaux (public / interne / confidentiel / restreint) et associer à chaque niveau des exigences : chiffrement, accès, journalisation, rétention.
- **Minimiser** : ne pas collecter ce qui n'est pas nécessaire, tronquer (4 derniers chiffres d'une carte), agréger, supprimer à échéance. La donnée la mieux protégée est celle qui n'existe pas.
- Durées de conservation définies et **appliquées automatiquement** (tâches de purge, règles de cycle de vie des stockages).
- Cartographier les flux vers les tiers (sous-traitants, API, analytics, LLM) — alimente le registre RGPD et le modèle LINDDUN.

## 2. Chiffrement en transit (TLS 1.3, mTLS)

À faire :
- **TLS 1.3** partout, TLS 1.2 toléré uniquement pour la compatibilité avec des suites AEAD et ECDHE ; TLS 1.0/1.1 et SSL désactivés.
- Flux **internes** chiffrés aussi (service à service en mTLS, connexions aux bases avec TLS vérifié : `sslmode=verify-full` pour PostgreSQL, `tls=true` + vérification du nom pour Redis/MongoDB).
- Vérifier systématiquement le certificat et le nom d'hôte côté client ; interdire `verify=False`, `InsecureSkipVerify`, `rejectUnauthorized: false`, `TrustAllCerts` (rechercher ces motifs dans le code).
- Suivre les profils Mozilla SSL Configuration Generator (« modern » si clients récents, « intermediate » sinon).

```nginx
ssl_protocols TLSv1.2 TLSv1.3;
ssl_prefer_server_ciphers off;                       # laisser le client choisir parmi des suites toutes fortes
ssl_ciphers ECDHE-ECDSA-AES128-GCM-SHA256:ECDHE-RSA-AES128-GCM-SHA256:ECDHE-ECDSA-AES256-GCM-SHA384:ECDHE-RSA-AES256-GCM-SHA384:ECDHE-ECDSA-CHACHA20-POLY1305:ECDHE-RSA-CHACHA20-POLY1305;
ssl_ecdh_curve X25519MLKEM768:X25519:prime256v1;     # hybride post-quantique (OpenSSL 3.5+), repli classique
ssl_session_tickets off;
ssl_stapling on; ssl_stapling_verify on;
add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
```

- **mTLS interne** : via maillage de services (Istio, Linkerd) ou identités SPIFFE/SPIRE ; certificats de courte durée (heures) renouvelés automatiquement — voir axe 3 §10.
- Mobile : App Transport Security sans exceptions (iOS), `cleartextTrafficPermitted="false"` (Android), épinglage avec précautions (`cibles/mobile.md`).

## 3. Certificats : automatisation ACME et calendrier 200 → 100 → 47 jours

Le CA/Browser Forum (Ballot SC-081v3) réduit la durée de vie maximale des certificats TLS publics : **200 jours depuis le 15 mars 2026**, **100 jours le 15 mars 2027**, **47 jours le 15 mars 2029** (réutilisation de la validation de domaine ramenée à 10 jours). Cela impose 8 à 12 renouvellements par an et par certificat : la gestion manuelle n'est plus tenable, et une majorité d'organisations a déjà subi une panne due à un certificat expiré.

À faire :
- **Inventaire centralisé** de tous les certificats (publics et internes) : domaine, emplacement de déploiement (load balancer, CDN, ingress, appliance), émetteur, expiration, propriétaire.
- **Automatisation ACME** (RFC 8555) de bout en bout, y compris le **déploiement** : cert-manager (Kubernetes), Caddy, Certbot/lego, services managés (ACM, Google-managed certificates, Azure). Défi DNS-01 pour les jokers et les services non exposés.
- Renouvellement à ~1/3 de la durée restante, avec ARI (ACME Renewal Information) si l'AC le propose.
- **Supervision** de l'expiration réelle vue de l'extérieur (sondes synthétiques) avec alerte à J-21 et J-7, indépendante de l'outil de renouvellement.
- CAA et surveillance Certificate Transparency (axe 1 §6).
- PKI interne : AC dédiée (step-ca, Vault PKI, AWS Private CA), certificats courts, clé de l'AC racine hors ligne ou en HSM.

## 4. Chiffrement au repos : disque, base, champ, application

| Niveau | Protège contre | Ne protège pas contre | Quand |
|---|---|---|---|
| Disque / volume (LUKS, EBS/PD chiffrés, BitLocker) | Vol physique du support, disque mis au rebut | Toute personne ou processus qui lit via le système en marche | Toujours (activer par défaut au niveau du compte cloud) |
| Base de données (TDE) | Vol des fichiers de base et sauvegardes brutes | DBA, injection SQL, compte applicatif compromis | Par défaut sur les bases managées |
| Champ / colonne | DBA, sauvegardes, accès SQL direct, partie des injections | Application compromise qui détient la clé | Données restreintes (identifiants nationaux, santé, secrets clients) |
| Application (avant stockage, clés par tenant) | Opérateur d'infrastructure, autres tenants, fuite d'une base partagée | Compromission du service qui déchiffre | Multi-locataire sensible, exigences BYOK |

Règle : plus le chiffrement est haut dans la pile, plus il protège contre des acteurs privilégiés, et plus il coûte (recherche, index, tri). Chiffrer au niveau champ les données dont la fuite serait grave, pas toute la base.

Recherche sur données chiffrées : index aveugle (HMAC de la valeur normalisée avec une clé dédiée) pour les recherches d'égalité ; attention aux fuites de fréquence.

## 5. Chiffrement par enveloppe avec KMS/HSM

Modèle standard des KMS cloud (AWS KMS, Google Cloud KMS, Azure Key Vault) et de Vault Transit :
1. Une **clé de données (DEK)** aléatoire, unique par objet (ou par lot), chiffre localement la donnée en AES-256-GCM.
2. La DEK est immédiatement **enveloppée** (chiffrée) par une **clé maîtresse (KEK)** conservée dans un KMS adossé à un HSM (FIPS 140-2/140-3 niveau 3), d'où elle ne sort jamais en clair.
3. On stocke ensemble le texte chiffré et la DEK chiffrée ; la DEK en clair est effacée de la mémoire.

Bénéfices : rotation rapide (on ré-enveloppe les DEK sans rechiffrer les téraoctets), rayon d'impact d'une fuite limité à un objet, isolation cryptographique par tenant (CMEK/BYOK, voire HYOK : clé gardée hors du cloud au prix d'une dépendance de disponibilité), **crypto-shredding** (détruire la clé = effacer irréversiblement les données, utile pour le droit à l'effacement et les sauvegardes).

```python
import os, boto3
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

kms = boto3.client("kms")
KEK = "arn:aws:kms:eu-central-1:111122223333:key/<id>"

def chiffrer(donnee: bytes, tenant: str, objet: str) -> dict:
    contexte = {"tenant": tenant, "objet": objet}          # lié cryptographiquement, journalisé par KMS
    dk = kms.generate_data_key(KeyId=KEK, KeySpec="AES_256", EncryptionContext=contexte)
    nonce = os.urandom(12)                                 # unique par (clé, message) — jamais réutilisé
    aad = f"{tenant}|{objet}".encode()                     # empêche de déplacer un chiffré vers un autre objet
    ct = AESGCM(dk["Plaintext"]).encrypt(nonce, donnee, aad)
    del dk["Plaintext"]                                    # effacement « au mieux » (Python ne garantit pas l'effacement mémoire)
    return {"v": 1, "dek": dk["CiphertextBlob"], "nonce": nonce, "ct": ct}

def dechiffrer(env: dict, tenant: str, objet: str) -> bytes:
    dek = kms.decrypt(CiphertextBlob=env["dek"], EncryptionContext={"tenant": tenant, "objet": objet})["Plaintext"]
    return AESGCM(dek).decrypt(env["nonce"], env["ct"], f"{tenant}|{objet}".encode())
```

Gouvernance des clés :
- **Politiques de clé** au moindre privilège : le rôle applicatif peut `GenerateDataKey`/`Decrypt` sur sa clé seulement, avec contexte de chiffrement obligatoire ; les administrateurs de clés ne peuvent pas déchiffrer (séparation des rôles).
- Rotation automatique annuelle des KEK (ou plus fréquente selon la politique) ; versionner le format (`"v": 1`) pour migrer.
- Journaliser chaque usage de clé (CloudTrail, Cloud Audit Logs) et alerter sur les volumes anormaux de `Decrypt`.
- Suppression de clé avec délai d'attente (7–30 jours) et alerte.
- Bibliothèques qui encapsulent ce modèle : AWS Encryption SDK, Google Tink (`KmsEnvelopeAead`), Vault Transit.

## 6. Choisir les algorithmes

| Usage | Recommandé | À bannir |
|---|---|---|
| Chiffrement symétrique authentifié | AES-256-GCM (nonce 96 bits unique), ChaCha20-Poly1305, XChaCha20-Poly1305 (nonce aléatoire 192 bits), AES-GCM-SIV si risque de réutilisation de nonce | ECB, CBC sans MAC, DES/3DES, RC4, Blowfish, chiffrement sans authentification |
| Hachage | SHA-256/384/512, SHA-3, BLAKE2/BLAKE3 | MD5, SHA-1 (interdit dans les modules FIPS après 2030) |
| Mots de passe | Argon2id, scrypt, bcrypt (axe 3 §3) | Tout hash rapide, même salé |
| MAC | HMAC-SHA-256 | MAC maison (`hash(cle + message)`) |
| Dérivation de clés | HKDF (depuis une clé), Argon2id/PBKDF2 (depuis un mot de passe) | Utiliser directement un mot de passe comme clé |
| Signatures (aujourd'hui) | Ed25519, ECDSA P-256, RSA-PSS ≥ 3072 bits | RSA < 2048, DSA, RSA PKCS#1 v1.5 pour du nouveau |
| Échange de clés | X25519 / ECDHE, hybride X25519MLKEM768 | RSA key transport, DH < 2048 |
| Post-quantique | ML-KEM (FIPS 203, ML-KEM-768 par défaut), ML-DSA (FIPS 204), SLH-DSA (FIPS 205) | Implémentations non auditées |
| Aléa | CSPRNG de l'OS (`secrets`, `crypto.randomBytes`, `SecureRandom`, `getrandom`) | `random`, `Math.random`, horodatage |

Règles :
- **Jamais de cryptographie maison** ni d'assemblage de primitives de bas niveau quand une construction de haut niveau existe (libsodium `crypto_secretbox`/`crypto_box`, Tink, `cryptography.fernet`/`AESGCM`).
- **Crypto-agilité** : identifiant d'algorithme et de version de clé dans chaque donnée chiffrée, pour pouvoir migrer sans tout casser.
- Limites d'AES-GCM avec nonces aléatoires : rester sous ~2³² messages par clé (d'où une DEK par objet).

## 7. Secrets applicatifs (coffre-fort)

Le KMS protège des clés qui n'en sortent jamais ; les **secrets applicatifs** (mots de passe de base, clés d'API tierces, jetons) relèvent d'un **coffre** distinct : HashiCorp Vault / OpenBao, AWS Secrets Manager, Azure Key Vault (secrets), Google Secret Manager, Infisical, Doppler.

À faire :
- Secrets injectés à l'exécution (fichier monté, SDK avec cache), jamais commités, jamais dans les images, éviter les variables d'environnement pour les plus sensibles.
- **Secrets dynamiques** quand c'est possible (Vault database secrets engine : identifiants de base générés par service et expirant).
- Rotation automatisée et testée ; propriétaire et date d'expiration pour chaque secret statique.
- Accès au coffre par identité de workload (axe 3), politiques par chemin, journalisation.
- Remplacer les secrets par de la fédération d'identité partout où elle existe.

## 8. Tokenisation, pseudonymisation, anonymisation

- **Tokenisation** : remplacer la donnée (numéro de carte, IBAN) par un jeton sans valeur, la correspondance vivant dans un coffre isolé (ou chez le prestataire de paiement). Sort la majorité des systèmes du périmètre PCI.
- **Pseudonymisation** (RGPD art. 4(5)) : remplacer les identifiants par des pseudonymes (HMAC avec clé séparée, ou table de correspondance protégée). Les données restent personnelles mais le risque baisse.
- **Anonymisation** : irréversible ; difficile à garantir (réidentification par croisement). Techniques : agrégation, k-anonymat/l-diversité, confidentialité différentielle pour les statistiques. Ne pas qualifier d'« anonymes » des données simplement hachées (un hash d'e-mail se réidentifie par dictionnaire).
- **Environnements hors production** : jamais de copie brute de la production ; données synthétiques ou masquées de façon irréversible.

## 9. Fuites hors stockage principal : journaux, URL, caches, environnements de test

À faire :
- **Journaux** : jamais de mots de passe, jetons, cookies, en-têtes `Authorization`, numéros de carte, secrets ; masquer les données personnelles ou les journaliser sous forme pseudonymisée. Filtre de redaction centralisé dans la bibliothèque de logs + tests.
- **URL** : pas de jetons, identifiants de session ou données personnelles dans les chemins et query strings (elles finissent dans les journaux, l'historique, le `Referer`).
- **Caches** : `Cache-Control: no-store` sur les réponses personnelles ; attention aux CDN qui mettent en cache des pages authentifiées (clé de cache, `Vary`, « web cache deception »).
- **Messages d'erreur, traces, dumps mémoire, rapports de crash, analytics, outils de support** : vérifier ce qui part chez les tiers.
- **LLM** : ce qui est envoyé à un modèle externe est un transfert de données (DLP, contrat, `cibles/ia.md`).
- **Sauvegardes** chiffrées avec des clés séparées de la production (axe 7).

## 10. Transition post-quantique

Les algorithmes asymétriques actuels (RSA, ECDSA, EdDSA, DH, ECDH) seront cassables par un ordinateur quantique suffisamment puissant. Le calendrier NIST (IR 8547) prévoit leur **dépréciation après 2030** et leur **interdiction après 2035** ; certaines administrations (notamment fédérales américaines) imposent des échéances plus proches. Le symétrique (AES-128/192/256) et SHA-2/SHA-3 restent approuvés.

Menace immédiate : **collecter maintenant, déchiffrer plus tard** (Harvest Now, Decrypt Later) — le trafic chiffré capturé aujourd'hui sera lisible demain s'il protège des données à longue durée de vie.

À faire dès maintenant :
1. **Activer l'échange de clés hybride `X25519MLKEM768`** sur TLS 1.3 (OpenSSL 3.5+, BoringSSL, Go ≥ 1.24, navigateurs récents le proposent déjà par défaut ; CDN majeurs le supportent). Le mode hybride reste accepté à long terme.
2. **Inventaire cryptographique (CBOM)** : certificats, PKI, protocoles, bibliothèques, HSM, micrologiciels, algorithmes utilisés dans le code (format CycloneDX CBOM). Outils de découverte : analyse de code (règles Semgrep/CodeQL sur les API crypto), scans réseau (testssl.sh), inventaire des certificats.
3. **Crypto-agilité** : abstraire les primitives derrière une interface, versionner les formats, pouvoir changer d'algorithme par configuration.
4. **Contrats fournisseurs** : exiger la crypto-agilité et le support FIPS 203/204/205 (HSM, PKI, VPN, appliances).
5. Prioriser par durée de vie de la confidentialité requise et par exposition (flux Internet, VPN, sauvegardes longues).
6. Signatures post-quantiques (ML-DSA, SLH-DSA) : planifier pour les mises à jour logicielles et les PKI à longue durée de vie (racines), en suivant la maturité de l'écosystème.

## 11. Vérification

| Contrôle | Comment vérifier |
|---|---|
| Configuration TLS | `testssl.sh https://exemple.fr`, `sslyze exemple.fr`, `openssl s_client -connect exemple.fr:443 -tls1_1` (doit échouer) |
| Hybride PQC | `openssl s_client -connect exemple.fr:443 -groups X25519MLKEM768` (OpenSSL 3.5+) → négociation réussie ; outils de navigateur (onglet Sécurité) |
| Vérification de certificat dans le code | Recherche de `verify=False`, `InsecureSkipVerify`, `rejectUnauthorized`, `ALLOW_ALL_HOSTNAME_VERIFIER` → zéro |
| Expiration | Sonde externe ; inventaire : aucun certificat < 21 jours non planifié |
| Chiffrement au repos | Politique cloud « chiffrement par défaut » activée ; aucun volume/bucket non chiffré dans le CSPM |
| Politique de clé | Le rôle applicatif ne peut pas utiliser la clé d'un autre service ; les admins de clés ne peuvent pas `Decrypt` |
| Journaux propres | Recherche dans les journaux de motifs de jetons (`eyJ`), `Authorization:`, numéros de carte (Luhn) → zéro |
| Algorithmes faibles | Recherche de `md5`, `sha1`, `DES`, `ECB`, `Math.random` dans le code des fonctions de sécurité |

## 12. Pièges fréquents

- « Les données sont chiffrées » = uniquement le chiffrement disque, inutile contre un compte applicatif ou une injection SQL.
- Nonce AES-GCM fixe ou compteur réinitialisé à chaque redémarrage (catastrophique : révèle le flux de clé et permet la falsification).
- Clé de chiffrement stockée dans la même base que les données, ou dans le dépôt.
- Désactiver la vérification TLS « en dev » et l'oublier en production.
- Certificats renouvelés automatiquement mais déployés à la main sur un load balancer oublié.
- Hacher des e-mails et appeler cela anonymisation.
- Copier la base de production en préprod pour « avoir des données réalistes ».
- Repousser l'inventaire cryptographique « jusqu'à ce que le post-quantique soit mûr » : c'est l'inventaire qui prend des années.

## 13. Checklist par palier

**Palier 1 — socle**
- [ ] TLS 1.3 (1.2 AEAD toléré) partout, y compris en interne vers les bases ; vérification de certificat jamais désactivée
- [ ] Renouvellement ACME automatisé + déploiement automatisé + sonde d'expiration
- [ ] Chiffrement au repos par défaut (volumes, bases, stockages, sauvegardes)
- [ ] Secrets dans un coffre, jamais dans le code ou les images
- [ ] Algorithmes approuvés uniquement ; aucune crypto maison
- [ ] Pas de données sensibles dans les journaux ni dans les URL

**Palier 2 — industrialisation**
- [ ] Chiffrement par enveloppe (KMS/HSM) avec contexte de chiffrement pour les données restreintes ; chiffrement au niveau champ
- [ ] Politiques de clé au moindre privilège, rotation automatique, alertes sur l'usage des clés
- [ ] mTLS service à service
- [ ] Inventaire centralisé des certificats prêt pour le palier 100 jours (mars 2027) puis 47 jours (mars 2029)
- [ ] Tokenisation des données de paiement ; données de test synthétiques ou masquées
- [ ] TLS hybride X25519MLKEM768 activé en bordure

**Palier 3 — haute criticité**
- [ ] Inventaire cryptographique (CBOM) complet et plan de migration PQC (PKI, HSM, signatures) avant 2030
- [ ] Clés par tenant (CMEK/BYOK), crypto-shredding opérationnel
- [ ] Secrets dynamiques à courte durée de vie
- [ ] Confidential Computing pour les traitements les plus sensibles (axe 5 §9)

Voir aussi : axe 3 (mots de passe, jetons), axe 5 (TEE), axe 7 (sauvegardes, journaux inviolables), `conformite/rgpd.md`, `conformite/pci-dss.md`, `cibles/mobile.md` (Keystore/Keychain).
