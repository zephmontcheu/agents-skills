#!/usr/bin/env python3
"""Vérifie les en-têtes de sécurité HTTP, les cookies et la configuration CORS d'une URL.

Usage :
    python verifier_entetes_http.py https://app.exemple.fr [--origine-test https://evil.example] [--json]
    python verifier_entetes_http.py https://api.exemple.fr/v1/profil --api

À utiliser uniquement sur des applications que l'on a le droit de tester (les siennes,
ou un environnement explicitement confié). Envoie une seule requête GET par URL
(plus les redirections, et une requête CORS si --origine-test est fourni).

Codes de sortie : 0 = aucun problème bloquant, 1 = au moins un problème « ❌ », 2 = erreur.
Aucune dépendance externe.
"""
from __future__ import annotations

import argparse
import json
import re
import ssl
import sys
import urllib.error
import urllib.request
from http.client import HTTPMessage
from urllib.parse import urljoin, urlparse

OK, ATTENTION, KO, INFO = "✅", "⚠️", "❌", "ℹ️"


class SansRedirection(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # noqa: D401 - on gère les redirections nous-mêmes
        return None


def requete(url: str, origine: str | None = None, timeout: float = 15.0):
    entetes = {"User-Agent": "verifier-entetes-securite/1.0"}
    if origine:
        entetes["Origin"] = origine
    req = urllib.request.Request(url, headers=entetes, method="GET")
    opener = urllib.request.build_opener(SansRedirection, urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    try:
        rep = opener.open(req, timeout=timeout)
        return rep.status, rep.headers
    except urllib.error.HTTPError as e:  # 3xx/4xx/5xx : on veut quand même les en-têtes
        return e.code, e.headers


def suivre(url: str, max_sauts: int = 5):
    chaine = []
    for _ in range(max_sauts + 1):
        statut, entetes = requete(url)
        chaine.append((url, statut, entetes))
        if statut in (301, 302, 303, 307, 308) and entetes.get("Location"):
            url = urljoin(url, entetes["Location"])
            continue
        break
    return chaine


def tous(entetes: HTTPMessage, nom: str) -> list[str]:
    return entetes.get_all(nom) or []


def analyser_csp(csp: str, resultats: list, api: bool):
    directives = {}
    for morceau in csp.split(";"):
        parties = morceau.strip().split()
        if parties:
            directives[parties[0].lower()] = [p for p in parties[1:]]
    script = directives.get("script-src", directives.get("default-src", []))
    a_nonce_hash = any(s.startswith(("'nonce-", "'sha256-", "'sha384-", "'sha512-")) for s in script)
    strict_dyn = "'strict-dynamic'" in script
    if api:
        if directives.get("default-src") == ["'none'"]:
            resultats.append((OK, "CSP", "default-src 'none' (adapté à une API)"))
        else:
            resultats.append((INFO, "CSP", "pour une réponse JSON, default-src 'none'; frame-ancestors 'none' suffit"))
        return
    if "'unsafe-inline'" in script and not (a_nonce_hash or strict_dyn):
        resultats.append((KO, "CSP script-src", "'unsafe-inline' sans nonce/hash : protection XSS quasi nulle"))
    if "'unsafe-eval'" in script:
        resultats.append((ATTENTION, "CSP script-src", "'unsafe-eval' présent"))
    if a_nonce_hash and strict_dyn:
        resultats.append((OK, "CSP script-src", "stricte (nonce/hash + 'strict-dynamic')"))
    elif a_nonce_hash:
        resultats.append((OK, "CSP script-src", "nonce/hash présents ('strict-dynamic' recommandé)"))
    elif script:
        resultats.append((ATTENTION, "CSP script-src", "liste de domaines : préférer nonces/hash + 'strict-dynamic'"))
    else:
        resultats.append((ATTENTION, "CSP script-src", "ni script-src ni default-src"))
    if ("*" in script or "https:" in script) and not (a_nonce_hash or strict_dyn):
        resultats.append((KO, "CSP script-src", "source joker (* ou https:) sans nonce/hash"))
    if directives.get("object-src") != ["'none'"] and directives.get("default-src") != ["'none'"]:
        resultats.append((ATTENTION, "CSP object-src", "object-src 'none' recommandé"))
    if "base-uri" not in directives:
        resultats.append((ATTENTION, "CSP base-uri", "base-uri 'none' (ou 'self') recommandé"))
    if "frame-ancestors" not in directives:
        resultats.append((ATTENTION, "CSP frame-ancestors", "absent (protection contre le clickjacking)"))
    if "require-trusted-types-for" in directives:
        resultats.append((OK, "Trusted Types", "require-trusted-types-for présent"))


def analyser(url: str, api: bool, origine_test: str | None) -> dict:
    resultats: list[tuple[str, str, str]] = []
    chaine = suivre(url)
    url_finale, statut, h = chaine[-1]

    # Redirections et HTTPS
    if urlparse(url).scheme == "http":
        if len(chaine) > 1 and urlparse(chaine[1][0]).scheme == "https":
            resultats.append((OK, "HTTP → HTTPS", f"redirection {chaine[0][1]} vers HTTPS"))
        else:
            resultats.append((KO, "HTTP → HTTPS", "pas de redirection immédiate vers HTTPS"))
    if urlparse(url_finale).scheme != "https":
        resultats.append((KO, "HTTPS", f"URL finale non HTTPS : {url_finale}"))

    # HSTS
    hsts = h.get("Strict-Transport-Security")
    if not hsts:
        resultats.append((KO, "HSTS", "absent"))
    else:
        m = re.search(r"max-age=(\d+)", hsts)
        age = int(m.group(1)) if m else 0
        if age >= 31536000:
            resultats.append((OK, "HSTS", hsts))
        elif age > 0:
            resultats.append((ATTENTION, "HSTS", f"max-age={age} (< 1 an : normal pendant la montée par paliers)"))
        else:
            resultats.append((KO, "HSTS", f"max-age invalide : {hsts}"))
        if "includesubdomains" not in hsts.lower():
            resultats.append((ATTENTION, "HSTS", "includeSubDomains absent"))

    # CSP
    csp = h.get("Content-Security-Policy")
    csp_ro = h.get("Content-Security-Policy-Report-Only")
    if csp:
        analyser_csp(csp, resultats, api)
    elif csp_ro:
        resultats.append((ATTENTION, "CSP", "uniquement en Report-Only (étape de déploiement)"))
        analyser_csp(csp_ro, resultats, api)
    else:
        resultats.append((ATTENTION if api else KO, "CSP", "absente"))

    # Autres en-têtes
    if (h.get("X-Content-Type-Options") or "").lower() != "nosniff":
        resultats.append((KO, "X-Content-Type-Options", "nosniff absent"))
    else:
        resultats.append((OK, "X-Content-Type-Options", "nosniff"))
    rp = h.get("Referrer-Policy")
    if not rp:
        resultats.append((ATTENTION, "Referrer-Policy", "absent (strict-origin-when-cross-origin recommandé)"))
    elif rp.lower() in ("unsafe-url", "no-referrer-when-downgrade"):
        resultats.append((KO, "Referrer-Policy", f"{rp} : fuite d'URL complètes"))
    else:
        resultats.append((OK, "Referrer-Policy", rp))
    if not api:
        if not h.get("Permissions-Policy"):
            resultats.append((ATTENTION, "Permissions-Policy", "absent"))
        if not h.get("Cross-Origin-Opener-Policy"):
            resultats.append((ATTENTION, "Cross-Origin-Opener-Policy", "absent (same-origin recommandé)"))
        if not h.get("Cross-Origin-Resource-Policy"):
            resultats.append((INFO, "Cross-Origin-Resource-Policy", "absent"))
        if not (csp and "frame-ancestors" in csp.lower()) and not h.get("X-Frame-Options"):
            resultats.append((KO, "Clickjacking", "ni frame-ancestors ni X-Frame-Options"))

    # En-têtes obsolètes ou bavards
    xxss = h.get("X-XSS-Protection")
    if xxss and xxss.strip() != "0":
        resultats.append((ATTENTION, "X-XSS-Protection", f"obsolète ({xxss}) : retirer ou mettre 0"))
    for obsolete in ("Public-Key-Pins", "Expect-CT", "Report-To"):
        if h.get(obsolete):
            resultats.append((ATTENTION, obsolete, "en-tête obsolète à retirer (Report-To → Reporting-Endpoints)"))
    for bavard in ("X-Powered-By", "X-AspNet-Version", "X-AspNetMvc-Version"):
        if h.get(bavard):
            resultats.append((ATTENTION, bavard, f"révèle la pile technique : {h.get(bavard)}"))
    serveur = h.get("Server") or ""
    if re.search(r"\d", serveur):
        resultats.append((ATTENTION, "Server", f"version exposée : {serveur}"))

    # Cache
    cc = (h.get("Cache-Control") or "").lower()
    if api and "no-store" not in cc:
        resultats.append((INFO, "Cache-Control", "no-store recommandé pour les réponses contenant des données personnelles"))

    # Cookies (sur toute la chaîne de redirections)
    for u, _, hh in chaine:
        for c in tous(hh, "Set-Cookie"):
            nom = c.split("=", 1)[0].strip()
            attrs = c.lower()
            manques = [a for a in ("secure", "httponly") if a not in attrs]
            if "samesite" not in attrs:
                manques.append("samesite")
            elif "samesite=none" in attrs and "secure" not in attrs:
                manques.append("Secure (obligatoire avec SameSite=None)")
            sens = re.search(r"sess|auth|token|jwt|sid", nom, re.I)
            if manques:
                resultats.append((KO if sens else ATTENTION, f"Cookie {nom}", "attributs manquants : " + ", ".join(manques)))
            else:
                prefixe = " (préfixe __Host-)" if nom.startswith("__Host-") else (" — préfixe __Host- recommandé" if sens else "")
                resultats.append((OK, f"Cookie {nom}", "Secure, HttpOnly, SameSite" + prefixe))

    # CORS
    acao = h.get("Access-Control-Allow-Origin")
    acac = (h.get("Access-Control-Allow-Credentials") or "").lower() == "true"
    if acao == "*" and acac:
        resultats.append((KO, "CORS", "Allow-Origin * avec Allow-Credentials true"))
    elif acao == "*":
        resultats.append((INFO, "CORS", "Allow-Origin * (acceptable seulement pour des ressources publiques)"))
    if origine_test:
        _, hc = requete(url_finale, origine=origine_test)
        refl = hc.get("Access-Control-Allow-Origin")
        cred = (hc.get("Access-Control-Allow-Credentials") or "").lower() == "true"
        if refl == origine_test and cred:
            resultats.append((KO, "CORS", f"origine arbitraire reflétée AVEC credentials ({origine_test})"))
        elif refl == origine_test:
            resultats.append((ATTENTION, "CORS", f"origine arbitraire reflétée ({origine_test})"))
        elif refl == "null":
            resultats.append((KO, "CORS", "origine 'null' autorisée"))
        else:
            resultats.append((OK, "CORS", f"origine de test non autorisée ({origine_test})"))

    return {
        "url": url,
        "url_finale": url_finale,
        "statut": statut,
        "redirections": [(u, s) for u, s, _ in chaine],
        "resultats": [{"niveau": n, "controle": c, "detail": d} for n, c, d in resultats],
        "bloquants": sum(1 for n, _, _ in resultats if n == KO),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("url")
    ap.add_argument("--api", action="store_true", help="la cible est une API JSON (règles CSP/cadres allégées)")
    ap.add_argument("--origine-test", help="origine étrangère pour tester la réflexion CORS (ex. https://evil.example)")
    ap.add_argument("--json", action="store_true", help="sortie JSON")
    a = ap.parse_args()
    if urlparse(a.url).scheme not in ("http", "https"):
        print("L'URL doit commencer par http:// ou https://", file=sys.stderr)
        return 2
    try:
        r = analyser(a.url, a.api, a.origine_test)
    except (urllib.error.URLError, OSError, ValueError) as e:
        print(f"Erreur de connexion : {e}", file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        print(f"# En-têtes de sécurité — {r['url']}")
        for u, s in r["redirections"]:
            print(f"  {s}  {u}")
        print()
        for x in r["resultats"]:
            print(f"{x['niveau']} {x['controle']} : {x['detail']}")
        print(f"\nProblèmes bloquants : {r['bloquants']}")
    return 1 if r["bloquants"] else 0


if __name__ == "__main__":
    sys.exit(main())
