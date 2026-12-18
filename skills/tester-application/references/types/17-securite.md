# Tests de sécurité applicative (`--type securite`)

> Intégrer la vérification de sécurité au pipeline et au cycle de test : SAST, SCA, détection de secrets, IaC, DAST, IAST, tests d'autorisation, et validation offensive. Pour **corriger** et durcir, utiliser le skill `securiser-application` ; ce fichier dit quels **tests** mettre en place et comment les industrialiser.

## Sommaire
1. Ce que ça prouve (et ne prouve pas)
2. Quand l'utiliser — signaux
3. Pourquoi
4. Outils par catégorie
5. Procédure d'implémentation par un agent
6. Exemples
7. Intégration CI
8. Définition de « fini »
9. Pièges
10. Dosage par profil

---

## 1. Ce que ça prouve (et ne prouve pas)

- **Prouve** : l'absence des motifs vulnérables connus dans le code (SAST), des dépendances vulnérables atteignables (SCA), des secrets versionnés, des mauvaises configurations d'infrastructure (IaC), de certaines failles observables à l'exécution (DAST/IAST), et le respect des règles d'autorisation testées.
- **Ne prouve pas** : l'absence de failles de logique métier ou d'enchaînements d'attaque (rôle des pentests et du red teaming), ni la sécurité de ce qui n'est pas dans le périmètre testé.

## 2. Quand l'utiliser — signaux

- Toute application exposée (le socle SAST + SCA + secrets est P0 partout).
- Authentification, autorisation, multi-locataire, paiement, données personnelles.
- Dépendances nombreuses sans Dependabot/Renovate ; pas de fichier de verrouillage.
- Dockerfile, Kubernetes, Terraform.
- Page de paiement (PCI DSS 6.4.3 / 11.6.1), produit livré chez l'utilisateur (CRA).

## 3. Pourquoi

- **OWASP Top 10:2025** (plus de 175 000 CVE et 589 CWE analysées) : A01 Broken Access Control (avec SSRF, BOLA, BFLA) ; A02 Security Misconfiguration (remontée de la 5e à la 2e place) ; A03 Software Supply Chain Failures (nouveau, attaques Shai Hulud, S1ngularity, paquets npm piratés en 2025) ; A09 Security Logging & Alerting Failures ; A10 Mishandling of Exceptional Conditions (fail-open, fuites de traces, conditions de course).
- **OWASP ASVS 5.0.0** (mai 2025) : 345 exigences en 17 chapitres, niveaux cumulatifs L1 (70), L2 (183), L3 (92) — la source d'exigences vérifiables pour écrire des tests.
- Avec ~270 nouvelles CVE par jour en 2026, trier au seul CVSS épuise les équipes : prioriser par KEV → EPSS → CVSS v4.0 → exposition et joignabilité.

## 4. Outils par catégorie

| Catégorie | Quand | Outils |
|---|---|---|
| Modélisation des menaces | conception | STRIDE sur les DFD, PASTA (systèmes critiques), LINDDUN (données personnelles) |
| SAST | chaque commit | Semgrep, CodeQL, SonarQube, SpotBugs+FindSecBugs (Java), Bandit (Python), gosec, Checkmarx |
| SCA (avec joignabilité) | chaque commit + quotidien | OSV-Scanner, Dependabot/Renovate, Trivy, Snyk, OWASP Dependency-Check, `npm audit`, `pip-audit`, `cargo audit` |
| Secrets | pré-commit + CI | gitleaks, TruffleHog, détection native de la forge |
| IaC et conteneurs | PR | Trivy, Checkov, Prowler (cloud), Kyverno/OPA (admission) |
| DAST authentifié | staging | OWASP ZAP (baseline/full scan, mode API), Invicti, Burp Suite |
| IAST | pendant les tests QA | agents d'instrumentation (moins de faux positifs) |
| Tests d'autorisation | PR | tests d'API BOLA/BFLA (`types/05-api.md`) |
| Fuzzing sécurité | nuit | `types/11-fuzzing.md` |
| Corrélation | continu | plateforme ASPM (déduplication, priorisation) |
| Supply chain | build | SBOM CycloneDX 1.6+/SPDX 3.0, provenance SLSA (v1.2 : Build L0–L3, Source L1–L4), signature Sigstore/Cosign |
| Validation offensive | annuel / release majeure | pentest, purple team, red team (TLPT DORA), BAS, VDP via `/.well-known/security.txt` (RFC 9116), bug bounty |

## 5. Procédure d'implémentation par un agent

1. **Socle CI** : ajouter SAST (Semgrep règles par défaut + règles maison), SCA, gitleaks, scan IaC/conteneurs ; commencer en rapport, puis bloquer sur les nouveaux constats critiques et élevés.
2. **Politique SCA** : bloquer une dépendance si elle est dans le catalogue KEV, ou EPSS élevé et code atteignable ; sinon ticket avec échéance. Vérifier que chaque nouvelle dépendance existe et est maintenue (paquets hallucinés par les LLM).
3. **Tests d'autorisation** au niveau API pour chaque ressource qui appartient à quelqu'un (deux comptes, deux tenants) et chaque fonction réservée à un rôle.
4. **Tests de configuration** : en-têtes (CSP avec nonces ou hashes + `strict-dynamic`, HSTS, `frame-ancestors`, COOP/COEP/CORP), cookies (`Secure`, `HttpOnly`, `SameSite`), CORS restrictif, absence d'en-têtes obsolètes (X-XSS-Protection, Expect-CT, HPKP), erreurs sans trace de pile.
5. **Tests de conditions exceptionnelles** (A10) : dépendance indisponible → refus (fail-closed), pas d'accès accordé par défaut ; exceptions qui ne fuient pas d'informations.
6. **OAuth/OIDC** : PKCE S256 obligatoire, rejet de `response_type=token` et du flux ROPC, `redirect_uri` en correspondance exacte, pas de jeton dans l'URL (OAuth 2.1 / RFC 9700).
7. **DAST authentifié** sur un environnement confié (ZAP en mode API avec la spec OpenAPI).
8. **Supply chain** : SBOM au build, provenance, signature ; vérification à l'admission.
9. Pour le détail des corrections : charger le skill `securiser-application` (axes 2, 3, 4).

## 6. Exemples

Test d'en-têtes de sécurité (Java, MockMvc) :

```java
@WebMvcTest(AccueilController.class)
class EnTetesSecuriteTest {
    @Autowired MockMvc mvc;

    @Test
    void les_reponses_portent_les_en_tetes_de_securite() throws Exception {
        mvc.perform(get("/"))
           .andExpect(header().string("Strict-Transport-Security", containsString("max-age=")))
           .andExpect(header().string("Content-Security-Policy", containsString("frame-ancestors 'none'")))
           .andExpect(header().string("X-Content-Type-Options", "nosniff"))
           .andExpect(header().doesNotExist("X-XSS-Protection"));
    }
}
```

Fail-closed quand le service d'autorisation est indisponible :

```java
@Test
void refuse_l_acces_si_le_moteur_d_autorisation_ne_repond_pas() {
    stubFor(post("/authz/check").willReturn(serverError()));
    given().port(port).auth().oauth2(jetonAlice)
        .when().get("/api/projets/P-1")
        .then().statusCode(anyOf(is(403), is(503)))
        .body(not(containsString("Exception")));
}
```

GitHub Actions — socle (extrait) :

```yaml
- uses: actions/checkout@<sha>
  with: { fetch-depth: 0 }
- name: Secrets
  uses: gitleaks/gitleaks-action@<sha>
- name: SAST
  run: semgrep scan --config p/default --config .semgrep/ --error --baseline-commit origin/main
- name: Dépendances
  run: osv-scanner scan --recursive .
- name: Image
  run: trivy image --severity CRITICAL,HIGH --exit-code 1 "$IMAGE"
```

ZAP baseline en mode API sur staging :

```bash
docker run --rm -t ghcr.io/zaproxy/zaproxy:stable zap-api-scan.py \
  -t https://staging.exemple.test/v3/api-docs -f openapi -r rapport-zap.html
```

## 7. Intégration CI

- Pré-commit : gitleaks.
- PR : SAST, SCA, secrets, IaC, tests d'autorisation et de configuration — **bloquant** sur les nouveaux constats critiques/élevés.
- Build : SBOM, provenance, signature.
- Staging : DAST authentifié (nuit ou avant release).
- Production : WAAP, détection à l'exécution (Falco/Tetragon), VDP ; pentest annuel et par release majeure.

## 8. Définition de « fini »

- Socle SAST/SCA/secrets/IaC bloquant sur le nouveau code.
- Tests BOLA/BFLA sur toutes les ressources sensibles ; tests d'en-têtes et de fail-closed.
- Politique de priorisation des vulnérabilités écrite (KEV, EPSS, joignabilité, CVSS v4.0).
- DAST planifié sur un environnement confié.

## 9. Pièges

- Activer tous les scanners en bloquant d'emblée : la CI devient rouge en permanence, puis on désactive tout.
- Trier uniquement par CVSS ; ignorer la joignabilité.
- Croire qu'une provenance SLSA prouve l'innocuité du code (elle prouve l'intégrité du build ; des paquets malveillants avec provenance valide ont existé en 2025).
- DAST ou pentest sur un système non confié.

## 10. Dosage par profil

- **Startup** : SAST/SCA/secrets bloquants, tests BOLA, en-têtes, pentest avant lancement public.
- **Scale-up** : ASVS L2, priorisation KEV/EPSS/joignabilité, SBOM CycloneDX + SLSA L2, DAST, pentest annuel.
- **Régulé** : ASVS L2/L3 (MASVS pour le mobile), SLSA Build L3, red team / TLPT, BAS, preuves archivées.
