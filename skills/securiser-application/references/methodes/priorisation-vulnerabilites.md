# Méthode — Prioriser les vulnérabilités (KEV, EPSS, SSVC, CVSS, atteignabilité)

> Utilisée par : `--mode audit` (classement des résultats de SCA/scanners), axe 4 (portes CI), axe 7 §6. Problème : des dizaines de milliers de CVE sont publiées chaque année (de l'ordre de 270 par jour en 2026) ; tout corriger tout de suite est impossible, et trier par score CVSS seul est inefficace — FIRST rappelle que le score de base CVSS mesure une gravité théorique, pas un risque.

## Sommaire
1. Les quatre signaux
2. Ordre de triage
3. SLA de correction
4. Appliquer en CI et dans un rapport
5. Cas particuliers
6. Outils

---

## 1. Les quatre signaux

| Signal | Ce qu'il dit | Source |
|---|---|---|
| **CISA KEV** (Known Exploited Vulnerabilities) | Exploitation **confirmée** dans la nature. Plus de 1 800 entrées fin 2026, soit moins de 0,5 % de toutes les CVE publiées | Catalogue CISA (JSON téléchargeable) ; aussi catalogues équivalents (ex. VulnCheck KEV) |
| **EPSS** (Exploit Prediction Scoring System, FIRST) | Probabilité (0 à 1) d'exploitation dans les 30 prochains jours, recalculée chaque jour | API FIRST EPSS |
| **SSVC** (Stakeholder-Specific Vulnerability Categorization) | Arbre de décision : état d'exploitation, exposition, automatisable, impact sur la mission → Track / Track* / Attend / Act | CISA SSVC ; utilisé par les directives fédérales américaines |
| **Atteignabilité** (reachability) | Existe-t-il un chemin d'exécution réel entre une entrée externe et la fonction vulnérable ? Le composant est-il chargé, la fonction appelée, l'option activée ? | Analyse d'atteignabilité des outils SCA, analyse manuelle, VEX |

Contexte de l'actif : **exposition** (Internet, interne, hors ligne), **criticité** (palier, données), **contrôles compensatoires** (WAF avec règle virtuelle, fonctionnalité désactivée).

CVSS v4.0 reste utile pour **départager**, en lisant le vecteur (réseau ? sans authentification ? sans interaction ?) plutôt que seulement le score.

## 2. Ordre de triage

1. **Urgence absolue** : vulnérabilité **présente dans KEV** sur un composant **exposé ou atteignable**. Près de 29 % des failles KEV sont exploitées le jour même de leur divulgation : ne pas attendre le cycle de release.
2. **Haute priorité** : EPSS élevé (ex. ≥ 0,1, à calibrer) **et** composant exposé/atteignable ; ou SSVC « Act ».
3. **Priorité normale** : le reste des vulnérabilités atteignables, classées par CVSS v4 et exposition. **Attention** : ne pas écarter automatiquement les failles exploitables à distance sans authentification ni interaction dont le score est intermédiaire (≈ 5,9 à 6,5) — elles peuvent rester très risquées.
4. **Bas** : non atteignable (documenter par VEX `not_affected` avec justification), environnements de développement isolés, dépendances de test uniquement.

Compléter par la **veille active** sur les menaces (CERT nationaux, avis des éditeurs, flux de renseignement) : les signaux publics ont du retard sur les exploitations les plus récentes.

## 3. SLA de correction

Indicatifs, à adapter au palier et à formaliser dans une politique :

| Catégorie | Exposé Internet | Interne |
|---|---|---|
| KEV atteignable | 48–72 h (mitigation immédiate si correctif indisponible) | 7 jours |
| Critique atteignable / EPSS élevé | 7 jours | 14 jours |
| Haute | 30 jours | 30–60 jours |
| Moyenne | 90 jours | 90 jours |
| Basse / non atteignable | Au fil des mises à jour | Au fil des mises à jour |

Exigences externes qui peuvent imposer des délais : directives gouvernementales pour les fournisseurs publics, PCI DSS (gestion de toutes les vulnérabilités, 11.3.1.1), CRA (« sans délai »), contrats clients.

Quand un correctif n'est pas disponible : **mitigation** (désactiver la fonctionnalité, règle WAF virtuelle, isolement réseau, configuration), documentée et datée, puis correction dès que possible.

## 4. Appliquer en CI et dans un rapport

En CI (axe 4 §6) :
- Porte **bloquante** : KEV ou critique atteignable avec correctif disponible, dans le code ou l'image qui part en production.
- Porte **d'alerte** : haute, EPSS élevé non atteignable confirmé.
- Exceptions dans un fichier versionné (identifiant, justification, propriétaire, date d'expiration), revues à expiration.

Enrichissement scriptable (exemple Python, sans dépendance) :

```python
import json, urllib.request
KEV = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
kev = {v["cveID"] for v in json.load(urllib.request.urlopen(KEV))["vulnerabilities"]}

def epss(cves):
    url = "https://api.first.org/data/v1/epss?cve=" + ",".join(cves)
    return {d["cve"]: float(d["epss"]) for d in json.load(urllib.request.urlopen(url))["data"]}

def priorite(cve, expose, atteignable, cvss, p_epss):
    if cve in kev and (expose or atteignable): return "P0-urgence"
    if atteignable and (p_epss >= 0.1 or cvss >= 9.0): return "P1"
    if atteignable: return "P2"
    return "P3"
```
(Exécuter là où l'accès réseau à ces sources est autorisé ; sinon utiliser les données KEV/EPSS intégrées aux outils SCA.)

Dans un rapport (`--mode audit`), pour chaque vulnérabilité de dépendance : CVE, composant et version, version corrigée, KEV oui/non, EPSS, atteignabilité (preuve ou « non vérifiée »), exposition, priorité P0–P3, action recommandée.

## 5. Cas particuliers

- **Pas de CVE** (failles de logique, mauvaises configurations, résultats de pentest) : utiliser la grille vraisemblance × impact de `methodes/modelisation-menaces.md` §5 et le palier.
- **Composants abandonnés** sans correctif : planifier le remplacement, isoler en attendant.
- **Images de conteneurs** : beaucoup de bruit sur des paquets OS non utilisés → images distroless (axe 5) plutôt que du tri sans fin.
- **Produits livrés aux clients** (CRA) : publier les avis de sécurité et le VEX, informer les clients concernés, notifier si exploitation active (`conformite/cra.md` §6).

## 6. Outils

- SCA avec KEV/EPSS/atteignabilité : OSV-Scanner, Trivy, Grype, Dependabot/GitHub, Snyk, Endor Labs, Semgrep Supply Chain…
- Agrégation et suivi : DefectDojo, plateformes ASPM.
- VEX : CycloneDX VEX, OpenVEX (`vexctl`), CSAF.
- Données : catalogue CISA KEV, API FIRST EPSS, base NVD, OSV.dev, GitHub Advisory Database.
