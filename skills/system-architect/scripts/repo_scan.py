"""Stack detection for system-architect (`arch_cli.py scan`), its package catalog, and safe repo paths."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

try:
    import tomllib  # Python 3.11+
except ModuleNotFoundError:  # pragma: no cover - Python 3.10 fallback
    tomllib = None  # type: ignore[assignment]

# Where projects usually keep decision records; the first folder that holds any wins.
ADR_DIRS = (
    "docs/architecture/ADRs",
    "docs/architecture/adr",
    "docs/architecture/decisions",
    "docs/adr",
    "docs/adrs",
    "docs/ADR",
    "docs/decisions",
    "doc/adr",
    "adr",
)

IGNORE_DIRS = {
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "dist",
    "build",
    ".next",
    "__pycache__",
    ".agents",
    "coverage",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
}

FRONTEND_PKGS = {
    "react",
    "react-dom",
    "next",
    "vue",
    "nuxt",
    "svelte",
    "@sveltejs/kit",
    "astro",
    "solid-js",
    "@angular/core",
    "vite",
}

BACKEND_PKGS = {
    "express",
    "fastify",
    "hono",
    "@nestjs/core",
    "koa",
    "fastapi",
    "flask",
    "django",
    "starlette",
    "litestar",
    "aiohttp",
    "gin-gonic/gin",
    "github.com/gin-gonic/gin",
    "github.com/gofiber/fiber/v2",
    "github.com/labstack/echo/v4",
    "axum",
    "actix-web",
    "spring-boot-starter-web",
    "spring-boot-starter-webflux",
    "quarkus-rest",
    "micronaut-http-server-netty",
}

DATABASE_PKGS = {
    "prisma",
    "@prisma/client",
    "drizzle-orm",
    "typeorm",
    "mongoose",
    "pg",
    "mysql2",
    "better-sqlite3",
    "@supabase/supabase-js",
    "sqlalchemy",
    "alembic",
    "psycopg",
    "psycopg2",
    "psycopg2-binary",
    "asyncpg",
    "sqlmodel",
    "prisma-client-py",
    "tortoise-orm",
    "redis",
    "ioredis",
    "@upstash/redis",
    "gorm.io/gorm",
    "sqlx",
    "spring-boot-starter-data-jpa",
    "spring-boot-starter-data-redis",
    "spring-boot-starter-data-mongodb",
    "hibernate-core",
    "postgresql",
    "mysql-connector-j",
    "jooq",
}

AI_PKGS = {
    "openai",
    "@anthropic-ai/sdk",
    "anthropic",
    "@google/genai",
    "@google/generative-ai",
    "google-genai",
    "ai",
    "@ai-sdk/openai",
    "@ai-sdk/anthropic",
    "langchain",
    "@langchain/core",
    "langgraph",
    "llama-index",
    "pydantic-ai",
    "crewai",
    "mastra",
    "@modelcontextprotocol/sdk",
    "mcp",
    "langchain4j",
    "spring-ai-starter-model-openai",
    "spring-ai-starter-model-anthropic",
}

QUEUE_WORKFLOW_PKGS = {
    "bullmq",
    "inngest",
    "@trigger.dev/sdk",
    "@temporalio/client",
    "@temporalio/worker",
    "temporalio",
    "celery",
    "dramatiq",
    "arq",
    "pg-boss",
    "spring-kafka",
    "spring-boot-starter-amqp",
    "temporal-sdk",
}

AUTH_PKGS = {
    "better-auth",
    "next-auth",
    "@auth/core",
    "@clerk/nextjs",
    "@clerk/clerk-sdk-node",
    "@workos-inc/node",
    "lucia",
    "passport",
    "authlib",
    "python-jose",
    "pyjwt",
    "spring-boot-starter-security",
    "spring-boot-starter-oauth2-resource-server",
}


JAVA_MANIFESTS = {"pom.xml", "build.gradle", "build.gradle.kts", "libs.versions.toml"}
MANIFESTS = JAVA_MANIFESTS | {
    "package.json", "pnpm-workspace.yaml", "pyproject.toml", "requirements.txt", "go.mod", "Cargo.toml",
}


def checked_path(root: Path, raw: str | Path, allow_outside: bool = False) -> Path:
    """Absolute path to write at, refusing symlinks.

    A cloned repo could ship `docs/` or `index.md` as a link to a file outside the project;
    following it would write there.
    """
    root = root.resolve()
    path = Path(os.path.normpath(root / raw))
    if path.is_relative_to(root):
        parts = path.relative_to(root).parts
        to_check = [root.joinpath(*parts[: i + 1]) for i in range(len(parts))]
    elif allow_outside:  # an explicit path chosen by the caller: only its last two levels are ours to judge
        to_check = [path.parent, path]
    else:
        raise ValueError(f"Refusing to write outside {root}: {path}")
    for part in to_check:
        if part.is_symlink():
            raise ValueError(f"Refusing to write through symlink {part}")
    return path


def _walk_files(root: Path, max_depth: int | None = None) -> list[Path]:
    results: list[Path] = []
    root_parts = len(root.resolve().parts)
    for dirpath, dirnames, filenames in os.walk(root):
        current = Path(dirpath)
        depth = len(current.resolve().parts) - root_parts
        dirnames[:] = [
            d
            for d in sorted(dirnames)
            if d not in IGNORE_DIRS and (not d.startswith(".") or d == ".github")
        ]
        if max_depth is not None and depth >= max_depth:
            dirnames[:] = []
        for fname in sorted(filenames):
            results.append(current / fname)
    return results


def _norm_py_pkg(spec: str) -> str:
    cleaned = spec.strip().split(";")[0].strip()
    match = re.match(r"^([A-Za-z0-9._-]+)", cleaned)
    if not match:
        return ""
    return match.group(1).lower().replace("_", "-")


def _parse_toml_fallback_deps(text: str) -> set[str]:
    pkgs: set[str] = set()
    for block in re.findall(r"dependencies\s*=\s*\[([^\]]*)\]", text, re.DOTALL):
        for item in re.findall(r"""['"]([^'"]+)['"]""", block):
            pkg = _norm_py_pkg(item)
            if pkg:
                pkgs.add(pkg)
    return pkgs


def _pnpm_workspaces(text: str) -> list[str]:
    """The `packages:` list of pnpm-workspace.yaml, without exclusions ("!...")."""
    block = re.search(r"(?ms)^packages:\s*$(.*?)(?=^[^\s#-]|\Z)", text)
    items = re.findall(r"(?m)^\s*-\s+['\"]?([^'\"\s#]+)", block.group(1)) if block else []
    return [item for item in items if not item.startswith("!")]


def _java_packages(name: str, text: str) -> set[str]:
    """Artifact names from a Maven pom.xml or a Gradle build file ("group:artifact:version")."""
    pattern = r"<artifactId>\s*([^<\s]+)" if name == "pom.xml" else r"""['"][\w.-]+:([\w.-]+)(?::[^'"]*)?['"]"""
    return {artifact.lower() for artifact in re.findall(pattern, text)}


def _extract_pkg_names(root: Path) -> tuple[set[str], list[str]]:
    pkgs: set[str] = set()
    workspaces: list[str] = []
    manifests = [
        p
        for p in _walk_files(root, max_depth=3)
        if p.name in MANIFESTS
    ]
    for manifest in manifests:
        name = manifest.name
        if name == "pnpm-workspace.yaml" or name in JAVA_MANIFESTS:
            text = manifest.read_text(encoding="utf-8", errors="replace")
            if name == "pnpm-workspace.yaml":
                workspaces.extend(_pnpm_workspaces(text))
            else:
                pkgs.update(_java_packages(name, text))
                workspaces.extend(re.findall(r"<module>\s*([^<\s]+)", text))
            continue
        if name == "package.json":
            try:
                data = json.loads(manifest.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            for section in ("dependencies", "devDependencies", "peerDependencies"):
                deps = data.get(section)
                if isinstance(deps, dict):
                    for key in deps:
                        pkgs.add(str(key).strip().lower())
            ws = data.get("workspaces")
            if isinstance(ws, list):
                workspaces.extend(str(x) for x in ws)
            elif isinstance(ws, dict) and isinstance(ws.get("packages"), list):
                workspaces.extend(str(x) for x in ws["packages"])
        elif name == "pyproject.toml":
            try:
                raw_text = manifest.read_text(encoding="utf-8")
            except OSError:
                continue
            if tomllib is None:
                pkgs.update(_parse_toml_fallback_deps(raw_text))
                continue
            try:
                data = tomllib.loads(raw_text)
            except tomllib.TOMLDecodeError:
                continue
            project = data.get("project", {})
            if isinstance(project, dict):
                for dep in project.get("dependencies", []) or []:
                    if isinstance(dep, str):
                        pkg = _norm_py_pkg(dep)
                        if pkg:
                            pkgs.add(pkg)
                opt = project.get("optional-dependencies", {})
                if isinstance(opt, dict):
                    for dep_list in opt.values():
                        if isinstance(dep_list, list):
                            for dep in dep_list:
                                if isinstance(dep, str):
                                    pkg = _norm_py_pkg(dep)
                                    if pkg:
                                        pkgs.add(pkg)
            dep_groups = data.get("dependency-groups", {})
            if isinstance(dep_groups, dict):
                for dep_list in dep_groups.values():
                    if isinstance(dep_list, list):
                        for dep in dep_list:
                            if isinstance(dep, str):
                                pkg = _norm_py_pkg(dep)
                                if pkg:
                                    pkgs.add(pkg)
            poetry_deps = data.get("tool", {}).get("poetry", {}).get("dependencies", {})
            if isinstance(poetry_deps, dict):
                for key in poetry_deps:
                    if key.lower() != "python":
                        pkgs.add(key.lower().replace("_", "-"))
        elif name == "requirements.txt":
            try:
                lines = manifest.read_text(encoding="utf-8").splitlines()
            except OSError:
                continue
            for line in lines:
                line = line.split("#", 1)[0].strip()
                if not line or line.startswith("-"):
                    continue
                pkg = _norm_py_pkg(line)
                if pkg:
                    pkgs.add(pkg)
        elif name == "go.mod":
            try:
                text = manifest.read_text(encoding="utf-8")
            except OSError:
                continue
            for match in re.finditer(r"^\s*([a-zA-Z0-9.\-_/]+)\s+v[0-9]", text, re.MULTILINE):
                pkgs.add(match.group(1).lower())
        elif name == "Cargo.toml":
            try:
                raw_text = manifest.read_text(encoding="utf-8")
            except OSError:
                continue
            if tomllib is None:
                continue
            try:
                data = tomllib.loads(raw_text)
            except tomllib.TOMLDecodeError:
                continue
            for section in ("dependencies", "dev-dependencies"):
                deps = data.get(section)
                if isinstance(deps, dict):
                    for key in deps:
                        pkgs.add(str(key).strip().lower())
    return pkgs, sorted(set(workspaces))


def cmd_scan(target: Path) -> dict[str, Any]:
    target = target.resolve()
    pkgs, workspaces = _extract_pkg_names(target)

    frontend = sorted(pkgs & FRONTEND_PKGS)
    backend = sorted(pkgs & BACKEND_PKGS)
    database = sorted(pkgs & DATABASE_PKGS)
    ai_sdks = sorted(pkgs & AI_PKGS)
    queues_workflows = sorted(pkgs & QUEUE_WORKFLOW_PKGS)
    auth = sorted(pkgs & AUTH_PKGS)

    arch_root = target / "docs" / "architecture"
    bp_dir = arch_root / "blueprints"
    rev_dir = arch_root / "reviews"
    adr_dir: str | None = None
    existing_adrs: list[str] = []
    for candidate in ADR_DIRS:
        records = (target / candidate).glob("*.md")
        existing_adrs = sorted(p.name for p in records if p.stem.lower() not in {"readme", "index", "template"})
        if existing_adrs:
            adr_dir = candidate
            break
    existing_blueprints = sorted(p.name for p in bp_dir.glob("*.md")) if bp_dir.is_dir() else []
    existing_reviews = sorted(p.name for p in rev_dir.glob("*.md")) if rev_dir.is_dir() else []

    wf_dir = target / ".github" / "workflows"
    ci_workflows = (
        sorted(p.name for p in wf_dir.iterdir() if p.is_file() and p.suffix in {".yml", ".yaml"})
        if wf_dir.is_dir()
        else []
    )
    tsconfig = (target / "tsconfig.json").is_file()

    fitness_configs: list[str] = []
    for cfg_name in (
        ".dependency-cruiser.js",
        ".dependency-cruiser.cjs",
        ".dependency-cruiser.json",
        "dependency-cruiser.js",
        ".importlinter",
        "importlinter.toml",
    ):
        if (target / cfg_name).is_file():
            fitness_configs.append(cfg_name)
    if "eslint-plugin-boundaries" in pkgs:
        fitness_configs.append("eslint-plugin-boundaries")

    top_level_dirs = sorted(
        p.name
        for p in target.iterdir()
        if p.is_dir() and p.name not in IGNORE_DIRS and (not p.name.startswith(".") or p.name == ".github")
    )

    has_saas = bool(frontend or backend or database or auth or queues_workflows)
    has_ai = bool(ai_sdks)
    if has_saas and has_ai:
        recommended_domain = "both"
    elif has_ai:
        recommended_domain = "ai"
    elif has_saas:
        recommended_domain = "saas"
    else:
        recommended_domain = None  # nothing recognised: ask instead of guessing

    return {
        "target": str(target),
        "top_level_dirs": top_level_dirs,
        "monorepo_workspaces": workspaces,
        "frontend": frontend,
        "backend": backend,
        "database": database,
        "ai_sdks": ai_sdks,
        "queues_workflows": queues_workflows,
        "auth": auth,
        "tsconfig": tsconfig,
        "ci_workflows": ci_workflows,
        "fitness_configs": sorted(set(fitness_configs)),
        "adr_dir": adr_dir,
        "existing_adrs": existing_adrs,
        "existing_blueprints": existing_blueprints,
        "existing_reviews": existing_reviews,
        "recommended_domain": recommended_domain,
    }
