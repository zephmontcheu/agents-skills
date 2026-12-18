#!/usr/bin/env python3
"""Repère le contexte de sécurité d'un dépôt : cibles probables (web, api, mobile,
desktop, ia), langages, frameworks, infrastructure et signaux de sécurité existants.

Usage :
    python detecter_contexte.py <racine_du_depot> [--json]

Aucune dépendance externe. Lecture seule : le script n'exécute rien du dépôt analysé.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

IGNORER = {".git", "node_modules", "vendor", ".venv", "venv", "env", "__pycache__", "dist",
           "build", "target", ".next", ".nuxt", ".gradle", "Pods", ".idea", ".vscode",
           "coverage", ".terraform", "bin", "obj", ".dart_tool", ".expo"}
TAILLE_MAX = 512 * 1024          # ne lit pas les fichiers plus gros
FICHIERS_MAX = 20000             # garde-fou sur les très gros dépôts

LANGAGES = {
    ".py": "Python", ".js": "JavaScript", ".mjs": "JavaScript", ".cjs": "JavaScript",
    ".ts": "TypeScript", ".tsx": "TypeScript", ".jsx": "JavaScript", ".java": "Java",
    ".kt": "Kotlin", ".kts": "Kotlin", ".swift": "Swift", ".m": "Objective-C", ".go": "Go",
    ".rs": "Rust", ".rb": "Ruby", ".php": "PHP", ".cs": "C#", ".c": "C", ".h": "C/C++",
    ".cpp": "C++", ".cc": "C++", ".hpp": "C++", ".dart": "Dart", ".scala": "Scala",
    ".vue": "Vue", ".svelte": "Svelte",
}

# (motif recherché dans les manifestes de dépendances, étiquette, cibles suggérées)
DEPENDANCES = [
    (r"\bnext\b", "Next.js", {"web"}), (r"\bnuxt\b", "Nuxt", {"web"}),
    (r"@sveltejs/kit", "SvelteKit", {"web"}), (r"\"react\"", "React", {"web"}),
    (r"\"vue\"", "Vue", {"web"}), (r"@angular/core", "Angular", {"web"}),
    (r"\"express\"", "Express", {"api", "web"}), (r"@nestjs/core", "NestJS", {"api"}),
    (r"\"fastify\"", "Fastify", {"api"}), (r"\"hono\"", "Hono", {"api"}),
    (r"graphql", "GraphQL", {"api"}), (r"@grpc/grpc-js|grpcio|google.golang.org/grpc", "gRPC", {"api"}),
    (r"\"electron\"", "Electron", {"desktop"}), (r"@tauri-apps|tauri\s*=", "Tauri", {"desktop"}),
    (r"\"react-native\"", "React Native", {"mobile"}), (r"\"expo\"", "Expo", {"mobile"}),
    (r"@capacitor/core|@ionic/", "Capacitor/Ionic", {"mobile"}),
    (r"(?i)\bdjango\b", "Django", {"web", "api"}), (r"(?i)\bflask\b", "Flask", {"web", "api"}),
    (r"(?i)\bfastapi\b", "FastAPI", {"api"}), (r"spring-boot", "Spring Boot", {"web", "api"}),
    (r"\brails\b", "Rails", {"web", "api"}), (r"laravel/framework", "Laravel", {"web", "api"}),
    (r"github.com/gin-gonic/gin|github.com/labstack/echo|github.com/gofiber", "Go web", {"api"}),
    (r"\baxum\b|\bactix-web\b|\brocket\b", "Rust web", {"api"}),
    (r"Microsoft.AspNetCore", "ASP.NET Core", {"web", "api"}),
    (r"Microsoft.Maui|UseMaui", ".NET MAUI", {"mobile", "desktop"}),
    (r"UseWPF|UseWindowsForms", "WPF/WinForms", {"desktop"}),
    (r"(?i)\bopenai\b", "OpenAI SDK", {"ia"}), (r"(?i)anthropic", "Anthropic SDK", {"ia"}),
    (r"(?i)langchain|langgraph", "LangChain", {"ia"}), (r"(?i)llama[-_]?index", "LlamaIndex", {"ia"}),
    (r"(?i)@modelcontextprotocol|\bmcp\b|fastmcp", "MCP", {"ia"}),
    (r"(?i)transformers|vllm|ollama|litellm|google-genai|@google/genai|mistralai", "LLM/inférence", {"ia"}),
    (r"(?i)chromadb|pinecone|weaviate|qdrant|pgvector|faiss|lancedb", "Base vectorielle (RAG)", {"ia"}),
]

MANIFESTES = {"package.json", "requirements.txt", "pyproject.toml", "Pipfile", "setup.py",
              "pom.xml", "build.gradle", "build.gradle.kts", "Gemfile", "composer.json",
              "go.mod", "Cargo.toml", "pubspec.yaml", "Podfile", "Package.swift"}

VERROUS = {"package-lock.json", "pnpm-lock.yaml", "yarn.lock", "bun.lockb", "poetry.lock",
           "Pipfile.lock", "uv.lock", "Gemfile.lock", "composer.lock", "go.sum", "Cargo.lock",
           "pubspec.lock", "Podfile.lock", "gradle.lockfile", "packages.lock.json"}


def parcourir(racine: Path):
    n = 0
    for dossier, sous_dossiers, fichiers in os.walk(racine):
        sous_dossiers[:] = [d for d in sous_dossiers if d not in IGNORER and not d.startswith(".cache")]
        for f in fichiers:
            n += 1
            if n > FICHIERS_MAX:
                return
            yield Path(dossier) / f


def lire(p: Path) -> str:
    try:
        if p.stat().st_size > TAILLE_MAX:
            return ""
        return p.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def analyser(racine: Path) -> dict:
    langages: Counter = Counter()
    cibles: dict[str, set[str]] = {}
    frameworks: set[str] = set()
    infra: set[str] = set()
    securite: set[str] = set()
    alertes: list[str] = []
    verrous: set[str] = set()
    manifestes: list[str] = []

    def cible(nom: str, raison: str):
        cibles.setdefault(nom, set()).add(raison)

    for p in parcourir(racine):
        rel = p.relative_to(racine).as_posix()
        nom = p.name
        ext = p.suffix.lower()
        if ext in LANGAGES:
            langages[LANGAGES[ext]] += 1

        if nom in MANIFESTES:
            manifestes.append(rel)
            contenu = lire(p)
            for motif, etiquette, cs in DEPENDANCES:
                if re.search(motif, contenu):
                    frameworks.add(etiquette)
                    for c in cs:
                        cible(c, f"{etiquette} ({rel})")
            if nom.startswith("build.gradle") and "com.android.application" in contenu:
                cible("mobile", f"application Android ({rel})")
            if nom == "pubspec.yaml" and "flutter" in contenu:
                frameworks.add("Flutter")
                cible("mobile", f"Flutter ({rel})")
        if nom in VERROUS:
            verrous.add(nom)

        # Mobile
        if nom == "AndroidManifest.xml":
            cible("mobile", f"Android ({rel})")
            c = lire(p)
            if 'android:allowBackup="true"' in c:
                alertes.append(f"{rel} : android:allowBackup=\"true\" (vérifier l'exclusion des données sensibles)")
            if 'usesCleartextTraffic="true"' in c:
                alertes.append(f"{rel} : usesCleartextTraffic=\"true\"")
            if 'android:debuggable="true"' in c:
                alertes.append(f"{rel} : android:debuggable=\"true\"")
        if nom == "Info.plist":
            c = lire(p)
            if "UIApplication" in c or "CFBundleIdentifier" in c:
                cible("mobile", f"iOS ({rel})")
            if "NSAllowsArbitraryLoads" in c and re.search(r"NSAllowsArbitraryLoads</key>\s*<true", c):
                alertes.append(f"{rel} : NSAllowsArbitraryLoads activé (ATS désactivé)")
        if rel.endswith(".xcodeproj/project.pbxproj"):
            cible("mobile", f"projet Xcode ({rel})")

        # Desktop
        if nom in ("tauri.conf.json", "tauri.conf.json5"):
            cible("desktop", f"Tauri ({rel})")
        if nom == "CMakeLists.txt" and re.search(r"add_executable|qt_add_executable", lire(p)):
            cible("desktop", f"exécutable natif CMake ({rel})")
        if ext in (".csproj", ".vbproj"):
            c = lire(p)
            for motif, etiquette, cs in DEPENDANCES:
                if re.search(motif, c):
                    frameworks.add(etiquette)
                    for x in cs:
                        cible(x, f"{etiquette} ({rel})")
            if re.search(r"<OutputType>WinExe</OutputType>", c):
                cible("desktop", f"application Windows ({rel})")
        if ext in (".entitlements",):
            cible("desktop", f"entitlements macOS ({rel})")

        # API
        if re.search(r"(openapi|swagger)[^/]*\.(ya?ml|json)$", nom, re.I):
            cible("api", f"contrat OpenAPI ({rel})")
        if ext in (".graphql", ".gql"):
            cible("api", f"schéma GraphQL ({rel})")
        if ext == ".proto":
            cible("api", f"protobuf/gRPC ({rel})")

        # IA
        if nom in ("mcp.json", ".mcp.json", "claude_desktop_config.json"):
            cible("ia", f"configuration MCP ({rel})")
        if ext in (".safetensors", ".gguf", ".onnx"):
            cible("ia", f"fichier de modèle ({rel})")
        if ext in (".pt", ".pth", ".pkl", ".bin") and "model" in rel.lower():
            alertes.append(f"{rel} : fichier de modèle au format sérialisé (pickle) — préférer safetensors")

        # Web (pages servies)
        if ext in (".html", ".jinja", ".jinja2", ".j2", ".erb", ".ejs", ".hbs", ".twig", ".cshtml", ".razor"):
            cible("web", f"templates/pages ({rel.split('/')[0]})")

        # Infrastructure
        if nom == "Dockerfile" or nom.endswith(".Dockerfile"):
            infra.add("Docker")
            c = lire(p)
            if not re.search(r"^\s*USER\s+", c, re.M):
                alertes.append(f"{rel} : aucune instruction USER (conteneur exécuté en root)")
            if re.search(r"^\s*FROM\s+\S+:latest\b", c, re.M):
                alertes.append(f"{rel} : image de base en :latest (épingler par digest)")
        if nom in ("docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"):
            infra.add("Docker Compose")
            if "/var/run/docker.sock" in lire(p):
                alertes.append(f"{rel} : socket Docker monté dans un conteneur")
        if nom == "Chart.yaml":
            infra.add("Helm")
        if ext in (".yaml", ".yml") and not rel.startswith(".github/"):
            c = lire(p)
            if re.search(r"^apiVersion:\s*\S+", c, re.M) and re.search(r"^kind:\s*(Deployment|Pod|StatefulSet|DaemonSet|Job|CronJob)", c, re.M):
                infra.add("Kubernetes")
                if re.search(r"privileged:\s*true", c):
                    alertes.append(f"{rel} : conteneur privileged")
                if "runAsNonRoot" not in c:
                    alertes.append(f"{rel} : runAsNonRoot absent")
        if ext == ".tf":
            infra.add("Terraform")
        if nom in ("serverless.yml", "serverless.yaml", "template.yaml", "sam.yaml"):
            infra.add("Serverless")
        if rel.startswith(".github/workflows/"):
            infra.add("GitHub Actions")
            c = lire(p)
            if "pull_request_target" in c:
                alertes.append(f"{rel} : déclencheur pull_request_target (vérifier qu'aucun code de fork n'est exécuté avec des secrets)")
            for ligne in re.findall(r"uses:\s*([^\s#]+)", c):
                if not ligne.startswith("./") and not re.search(r"@[0-9a-f]{40}$", ligne):
                    alertes.append(f"{rel} : action non épinglée par SHA ({ligne})")
                    break
        if nom == ".gitlab-ci.yml":
            infra.add("GitLab CI")
        if nom in ("Jenkinsfile", "azure-pipelines.yml", "bitbucket-pipelines.yml"):
            infra.add(nom)

        # Signaux de sécurité existants
        low = nom.lower()
        if low == "security.md":
            securite.add("SECURITY.md")
        if rel.endswith(".well-known/security.txt"):
            securite.add("security.txt")
        if low in (".gitleaks.toml", "gitleaks.toml", ".trufflehog.yml"):
            securite.add("détection de secrets")
        if low in ("dependabot.yml", "renovate.json", ".renovaterc", ".renovaterc.json", "renovate.json5"):
            securite.add("mises à jour automatiques des dépendances")
        if low in (".semgrep.yml", "semgrep.yml") or rel.startswith(".semgrep/"):
            securite.add("Semgrep")
        if rel.startswith(".github/workflows/"):
            c = lire(p)
            for motif, etiquette in (("codeql", "CodeQL"), ("semgrep", "Semgrep"), ("gitleaks", "gitleaks"),
                                     ("trivy", "Trivy"), ("osv-scanner", "OSV-Scanner"), ("zap", "OWASP ZAP"),
                                     ("cosign", "Cosign"), ("attest-build-provenance", "provenance SLSA"),
                                     ("syft", "SBOM (Syft)"), ("cyclonedx", "SBOM (CycloneDX)")):
                if motif in c.lower():
                    securite.add(etiquette)
        if low.startswith(".env") and low not in (".env.example", ".env.sample", ".env.template", ".env.dist"):
            alertes.append(f"{rel} : fichier .env présent dans le dépôt (vérifier qu'il ne contient aucun secret et qu'il est ignoré)")
        if ext in (".pem", ".key", ".p12", ".pfx", ".jks", ".keystore") and "test" not in rel.lower():
            alertes.append(f"{rel} : fichier de clé/certificat versionné")

    if manifestes and not verrous:
        alertes.append("Aucun fichier de verrouillage des dépendances détecté")
    if "api" not in cibles and "web" in cibles and any(f in frameworks for f in ("Express", "Django", "Flask", "FastAPI", "Spring Boot", "Rails", "Laravel", "ASP.NET Core")):
        cible("api", "framework serveur (routes probablement exposées en API)")

    return {
        "racine": str(racine),
        "cibles_suggerees": {k: sorted(v)[:6] for k, v in sorted(cibles.items())},
        "langages": dict(langages.most_common(8)),
        "frameworks": sorted(frameworks),
        "infrastructure": sorted(infra),
        "controles_securite_detectes": sorted(securite),
        "verrous_dependances": sorted(verrous),
        "alertes": alertes[:60],
        "axes_a_regarder_en_priorite": axes_prioritaires(cibles, infra, securite, alertes),
    }


def axes_prioritaires(cibles, infra, securite, alertes) -> list[str]:
    axes = []
    if not {"détection de secrets", "gitleaks", "Semgrep", "CodeQL"} & securite:
        axes.append("4 (aucune porte SAST/secrets détectée en CI)")
    if {"Docker", "Kubernetes"} & infra:
        axes.append("5 (conteneurs/Kubernetes présents)")
    if "api" in cibles or "web" in cibles:
        axes.append("3 (autorisation par objet sur les routes)")
        axes.append("2 (en-têtes, configuration, erreurs)")
    if "ia" in cibles:
        axes.append("3 et 5 pour les agents (identité, bacs à sable) — voir cibles/ia.md")
    if not {"security.txt", "SECURITY.md"} & securite:
        axes.append("7 (aucune politique de divulgation détectée)")
    return axes


def afficher(r: dict) -> None:
    print(f"# Contexte détecté — {r['racine']}\n")
    print("## Cibles suggérées (--cible)")
    if not r["cibles_suggerees"]:
        print("- aucune détectée automatiquement : préciser --cible")
    for c, raisons in r["cibles_suggerees"].items():
        print(f"- **{c}** : " + " ; ".join(raisons))
    print("\n## Langages : " + (", ".join(f"{k} ({v})" for k, v in r["langages"].items()) or "—"))
    print("## Frameworks : " + (", ".join(r["frameworks"]) or "—"))
    print("## Infrastructure : " + (", ".join(r["infrastructure"]) or "—"))
    print("## Contrôles de sécurité détectés : " + (", ".join(r["controles_securite_detectes"]) or "aucun"))
    print("## Fichiers de verrouillage : " + (", ".join(r["verrous_dependances"]) or "aucun"))
    print("\n## Alertes rapides (à confirmer)")
    for a in r["alertes"] or ["aucune"]:
        print(f"- {a}")
    print("\n## Axes à regarder en priorité")
    for a in r["axes_a_regarder_en_priorite"] or ["—"]:
        print(f"- {a}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("racine", nargs="?", default=".")
    ap.add_argument("--json", action="store_true", help="sortie JSON")
    a = ap.parse_args()
    racine = Path(a.racine).resolve()
    if not racine.is_dir():
        print(f"Dossier introuvable : {racine}", file=sys.stderr)
        return 2
    r = analyser(racine)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        afficher(r)
    return 0


if __name__ == "__main__":
    sys.exit(main())
