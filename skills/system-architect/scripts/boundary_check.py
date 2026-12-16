"""Module-boundary analysis for system-architect (`arch_cli.py boundary-check`)."""

from __future__ import annotations

import ast
import json
import re
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any

from repo_scan import (
    AI_PKGS,
    AUTH_PKGS,
    BACKEND_PKGS,
    DATABASE_PKGS,
    FRONTEND_PKGS,
    QUEUE_WORKFLOW_PKGS,
    _walk_files,
)

ANALYZED_EXTS = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".py"}
# Reported when present but not analyzed, so that a PASS never hides them.
OTHER_SOURCE_EXTS = {
    ".go", ".java", ".kt", ".rs", ".rb", ".php", ".cs", ".swift", ".scala", ".ex", ".vue", ".svelte", ".mts", ".cts", ".cjs",
}

FORBIDDEN_DOMAIN_OUTER_SEGMENTS = {
    "infra",
    "infrastructure",
    "interfaces",
    "adapters",
    "controllers",
    "routes",
    "ui",
    "application",
}

FORBIDDEN_APP_OUTER_SEGMENTS = {
    "interfaces",
    "controllers",
    "routes",
    "ui",
}

# Everything the stack scan recognises, plus SDKs, HTTP clients and import names it does not list.
FORBIDDEN_DOMAIN_PKGS = (
    FRONTEND_PKGS | BACKEND_PKGS | DATABASE_PKGS | AI_PKGS | QUEUE_WORKFLOW_PKGS | AUTH_PKGS
) | {
    "@aws-sdk/client-s3", "aws-sdk", "boto3", "botocore", "firebase-admin", "stripe", "twilio", "resend",
    "axios", "httpx", "requests", "jose", "jwt", "kafkajs", "pika",
    "knex", "kysely", "sequelize", "mongodb", "pymongo", "mysql", "pymysql", "aiomysql", "psycopg-pool", "sqlite3",
}

# "@nestjs/core" in the catalog also covers "@nestjs/common", and so on.
FORBIDDEN_DOMAIN_SCOPES = {p.split("/")[0] for p in FORBIDDEN_DOMAIN_PKGS if p.startswith("@")}


def _is_test_file(path: Path) -> bool:
    name = path.name
    return (
        ".test." in name
        or ".spec." in name
        or name.startswith("test_")
        or name.endswith("_test.py")
        or "tests" in path.parts
        or "__tests__" in path.parts
    )


def _load_ts_aliases(root: Path) -> tuple[Path, dict[str, list[str]]]:
    tsconfig_path = root / "tsconfig.json"
    if not tsconfig_path.is_file():
        return root, {}
    try:
        raw = tsconfig_path.read_text(encoding="utf-8")
        # Globs ("**/*.ts") and URLs contain comment markers, so only text outside strings may be removed.
        cleaned = re.sub(
            r'("(?:\\.|[^"\\])*")|,(?=\s*[}\]])', lambda m: m.group(1) or "", _strip_js_comments(raw)
        )
        data = json.loads(cleaned)
    except (OSError, json.JSONDecodeError):
        return root, {}
    co = data.get("compilerOptions") or {}
    base_url = (root / str(co.get("baseUrl") or ".")).resolve()
    paths = co.get("paths") or {}
    if not isinstance(paths, dict):
        paths = {}
    return base_url, {str(k): [str(v) for v in vals] for k, vals in paths.items() if isinstance(vals, list)}


def _resolve_ts_candidate(base: Path, all_files: set[Path]) -> Path | None:
    candidates = [
        base,
        *(Path(f"{base}{ext}") for ext in (".ts", ".tsx", ".js", ".jsx", ".mjs")),
        *(base / f"index{ext}" for ext in (".ts", ".tsx", ".js", ".jsx", ".mjs")),
    ]
    if base.suffix in {".js", ".jsx", ".mjs"}:  # ESM TypeScript writes "./x.js" for x.ts
        candidates += [base.with_suffix(".ts"), base.with_suffix(".tsx")]
    for c in candidates:
        rc = c.resolve()
        if rc in all_files:
            return rc
    return None


def _resolve_js_import(
    source: Path,
    spec: str,
    all_files: set[Path],
    ts_base: Path,
    ts_paths: dict[str, list[str]],
) -> Path | None:
    if spec.startswith("."):
        return _resolve_ts_candidate((source.parent / spec).resolve(), all_files)
    for pattern, targets in ts_paths.items():
        if "*" in pattern:
            prefix, suffix = pattern.split("*", 1)
            if spec.startswith(prefix) and spec.endswith(suffix):
                mid = spec[len(prefix) : len(spec) - len(suffix) if suffix else None]
                for t in targets:
                    mapped = t.replace("*", mid)
                    hit = _resolve_ts_candidate((ts_base / mapped).resolve(), all_files)
                    if hit:
                        return hit
        elif spec == pattern:
            for t in targets:
                hit = _resolve_ts_candidate((ts_base / t).resolve(), all_files)
                if hit:
                    return hit
    return None


def _strip_js_comments(text: str) -> str:
    """Replace JS/TS comments with spaces while preserving newlines and string literals."""
    out: list[str] = []
    i = 0
    n = len(text)
    quote: str | None = None
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if quote is not None:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(nxt)
                i += 2
                continue
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in ("'", '"', "`"):
            quote = ch
            out.append(ch)
            i += 1
            continue
        if ch == "/" and nxt == "/":
            while i < n and text[i] != "\n":
                out.append(" ")
                i += 1
            continue
        if ch == "/" and nxt == "*":
            out.append("  ")
            i += 2
            while i < n and not (text[i] == "*" and i + 1 < n and text[i + 1] == "/"):
                out.append("\n" if text[i] == "\n" else " ")
                i += 1
            if i < n:
                out.append("  ")
                i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


_JS_IMPORT = re.compile(
    r"""(?:\b(?:import|export)\b\s*(?P<clause>[\w\s{},*$]*?\bfrom\s*)?|\brequire\s*\(\s*|\bimport\s*\(\s*)['"](?P<spec>[^'"]+)['"]"""
)


def _is_type_only_clause(clause: str) -> bool:
    """True for `type X from`, `type { X } from` and `{ type X, type Y } from`."""
    if re.match(r"type\s+(?!from\b)", clause):
        return True
    named = re.fullmatch(r"\{([^}]*)\}\s*from\s*", clause)
    names = [n.strip() for n in named.group(1).split(",") if n.strip()] if named else []
    return bool(names) and all(re.match(r"type\s+\w", n) for n in names)


# (line, import specifier, resolved file in the repo or None, erased at runtime)
Import = tuple[int, str, "Path | None", bool]


def _extract_js_imports(
    path: Path,
    text: str,
    all_files: set[Path],
    ts_base: Path,
    ts_paths: dict[str, list[str]],
) -> list[Import]:
    cleaned = _strip_js_comments(text)
    results: list[Import] = []
    for m in _JS_IMPORT.finditer(cleaned):
        spec = m.group("spec")
        lineno = cleaned.count("\n", 0, m.start()) + 1
        resolved = _resolve_js_import(path, spec, all_files, ts_base, ts_paths)
        results.append((lineno, spec, resolved, _is_type_only_clause(m.group("clause") or "")))
    return results


def _extract_py_imports(path: Path, text: str, root: Path, all_files: set[Path]) -> list[Import]:
    try:
        tree = ast.parse(text, filename=str(path))
    except SyntaxError:
        return []

    def resolve(bases: list[Path], module: str) -> Path | None:
        for base in bases:
            target = base / module.replace(".", "/")
            for cand in (Path(f"{target}.py"), target / "__init__.py"):
                if cand.resolve() in all_files:
                    return cand.resolve()
        return None

    type_only: set[ast.AST] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.If) and ast.unparse(node.test) in {"TYPE_CHECKING", "typing.TYPE_CHECKING"}:
            type_only.update(child for stmt in node.body for child in ast.walk(stmt))

    absolute = [root, root / "src"]
    results: list[Import] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                results.append((node.lineno, alias.name, resolve(absolute, alias.name), node in type_only))
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            bases = [path.parents[min(node.level, len(path.parents)) - 1]] if node.level else absolute
            prefix = "." * node.level + module
            package = resolve(bases, module)
            for alias in node.names:
                # `from pkg import b` may load the submodule pkg/b.py rather than a name of pkg/__init__.py.
                submodule = resolve(bases, f"{module}.{alias.name}" if module else alias.name)
                spec = f"{prefix.rstrip('.') + '.' if module else prefix}{alias.name}" if submodule else prefix
                entry = (node.lineno, spec, submodule or package, node in type_only)
                if entry not in results:
                    results.append(entry)
    return results


def _canonical_cycle(cycle: list[Path]) -> tuple[Path, ...]:
    core = cycle[:-1]
    min_idx = min(range(len(core)), key=lambda i: str(core[i]))
    rotated = core[min_idx:] + core[:min_idx]
    return tuple(rotated)


def _find_cycles(graph: dict[Path, list[Path]]) -> list[list[Path]]:
    visited: set[Path] = set()
    on_stack: set[Path] = set()
    stack: list[Path] = []
    seen_canonical: set[tuple[Path, ...]] = set()
    cycles: list[list[Path]] = []

    def dfs(node: Path) -> None:
        visited.add(node)
        on_stack.add(node)
        stack.append(node)
        for nxt in graph.get(node, []):
            if nxt not in visited:
                dfs(nxt)
            elif nxt in on_stack:
                idx = stack.index(nxt)
                cyc = stack[idx:] + [nxt]
                canon = _canonical_cycle(cyc)
                if canon not in seen_canonical:
                    seen_canonical.add(canon)
                    cycles.append(cyc)
        stack.pop()
        on_stack.remove(node)

    for node in sorted(graph):
        if node not in visited:
            dfs(node)
    return cycles


def _pkg_root_name(spec: str) -> str:
    if spec.startswith("@"):
        return "/".join(spec.split("/")[:2]).lower()
    return spec.split("/")[0].split(".")[0].lower().replace("_", "-")


def _imports_outer_layer(source: Path, spec: str, resolved: Path | None, outer: set[str]) -> bool:
    """Does this repo-local import point at one of the `outer` layer folders?"""
    if resolved is not None:
        # Only folders below the common parent count: in packages/ui/src/domain, "ui" is a package, not a layer.
        src_dir, dst_dir = source.parent.parts, resolved.parent.parts
        shared = next((i for i, (a, b) in enumerate(zip(src_dir, dst_dir)) if a != b), min(len(src_dir), len(dst_dir)))
        return any(p.lower() in outer for p in dst_dir[shared:])
    if spec.startswith("."):
        segs = [s.lower() for s in re.split(r"[/\\]", spec) if s and s not in (".", "..")]
        return any(s in outer for s in segs[:-1])
    return False


def _is_forbidden_domain_import(source: Path, spec: str, resolved: Path | None) -> bool:
    if resolved is not None or spec.startswith("."):
        return _imports_outer_layer(source, spec, resolved, FORBIDDEN_DOMAIN_OUTER_SEGMENTS)
    root_pkg = _pkg_root_name(spec)
    if root_pkg in FORBIDDEN_DOMAIN_PKGS or root_pkg.split("/")[0] in FORBIDDEN_DOMAIN_SCOPES:
        return True
    segs = [s.lower() for s in re.split(r"[/\\.]", spec) if s]
    return any(s in FORBIDDEN_DOMAIN_OUTER_SEGMENTS for s in segs)


def _is_generated(path: Path, text: str) -> bool:
    if path.name.endswith(".d.ts") or re.search(r"\.(gen|generated)\.\w+$|_pb2(_grpc)?\.py$", path.name):
        return True
    if {"generated", "__generated__"} & {p.lower() for p in path.parent.parts}:
        return True
    header = "\n".join(text.splitlines()[:10])
    return bool(re.search(r"@generated|auto-?generated|do not (edit|modify)", header, re.IGNORECASE))


def _changed_files(target: Path, ref: str) -> set[str]:
    """Files changed since `ref` branched off, uncommitted and untracked ones included, relative to target."""

    def git(*args: str) -> str:
        res = subprocess.run(["git", "-C", str(target), *args], capture_output=True, text=True, check=False)
        if res.returncode != 0:
            raise ValueError(f"Cannot compare with '{ref}': {res.stderr.strip() or 'git failed'}")
        return res.stdout

    if ref.startswith("-"):
        raise ValueError(f"Invalid git ref: {ref}")
    base = git("merge-base", ref, "HEAD").strip()
    changed = git("diff", "--name-only", "--relative", "-z", base, "--")
    untracked = git("ls-files", "--others", "--exclude-standard", "-z")
    return {f for f in (changed + untracked).split("\0") if f}


def _consumer_group(path: Path, target: Path) -> str:
    parts = [p.lower() for p in path.relative_to(target).parts[:-1]]
    if "shared" in parts:
        return "shared"
    filtered = [p for p in parts if p not in ("src", "app", "lib")]
    return filtered[0] if filtered else "root"


def cmd_boundary_check(
    target: Path, max_lines: int = 500, critical_lines: int = 1000, changed_since: str | None = None
) -> dict[str, Any]:
    target = target.resolve()
    if not target.is_dir():
        raise NotADirectoryError(f"Target directory not found: {target}")
    changed = _changed_files(target, changed_since) if changed_since else None
    repo_files = _walk_files(target)
    source_files = [p.resolve() for p in repo_files if p.suffix in ANALYZED_EXTS and not _is_test_file(p)]
    not_analyzed = Counter(p.suffix for p in repo_files if p.suffix in OTHER_SOURCE_EXTS)
    all_files_set = set(source_files)
    ts_base, ts_paths = _load_ts_aliases(target)
    graph: dict[Path, list[Path]] = {p: [] for p in source_files}
    shared_consumers: dict[Path, set[str]] = {}
    findings: list[dict[str, Any]] = []

    for f in source_files:
        rel_file = str(f.relative_to(target))
        try:
            text = f.read_text(encoding="utf-8")
        except OSError:
            continue
        line_count = len(text.splitlines())
        if _is_generated(f.relative_to(target), text):
            pass
        elif line_count > critical_lines:
            findings.append(
                {
                    "check_id": "A7",
                    "severity": "BLOCKER",
                    "file": rel_file,
                    "line": 1,
                    "message": f"File has {line_count} lines (exceeds critical threshold {critical_lines}).",
                }
            )
        elif line_count > max_lines:
            findings.append(
                {
                    "check_id": "A7",
                    "severity": "HIGH",
                    "file": rel_file,
                    "line": 1,
                    "message": f"File has {line_count} lines (exceeds {max_lines}-line target).",
                }
            )

        dir_parts = [part.lower() for part in f.relative_to(target).parts[:-1]]
        in_domain = "domain" in dir_parts
        in_application = "application" in dir_parts and not in_domain
        imports = (
            _extract_py_imports(f, text, target, all_files_set)
            if f.suffix == ".py"
            else _extract_js_imports(f, text, all_files_set, ts_base, ts_paths)
        )
        for lineno, spec, resolved, type_only in imports:
            if resolved is not None and resolved != f:
                if not type_only:
                    graph[f].append(resolved)
                res_parts = [p.lower() for p in resolved.relative_to(target).parts[:-1]]
                if "shared" in res_parts and "shared" not in dir_parts:
                    shared_consumers.setdefault(resolved, set()).add(_consumer_group(f, target))
            if in_domain and _is_forbidden_domain_import(f, spec, resolved):
                findings.append(
                    {
                        "check_id": "A3",
                        "severity": "BLOCKER",
                        "file": rel_file,
                        "line": lineno,
                        "message": f"Domain module imports infrastructure/framework dependency '{spec}'.",
                    }
                )
            elif in_application and _imports_outer_layer(f, spec, resolved, FORBIDDEN_APP_OUTER_SEGMENTS):
                findings.append(
                    {
                        "check_id": "A3",
                        "severity": "BLOCKER",
                        "file": rel_file,
                        "line": lineno,
                        "message": f"Application module imports outer interface/controller '{spec}'.",
                    }
                )

    for shared_file, consumers in sorted(shared_consumers.items()):
        if len(consumers) == 1:
            findings.append(
                {
                    "check_id": "A4",
                    "severity": "HIGH",
                    "file": str(shared_file.relative_to(target)),
                    "line": 1,
                    "message": f"Premature shared/ extraction: only 1 consumer module ({next(iter(consumers))}); require >= 2.",
                }
            )

    for cyc in _find_cycles(graph):
        rel_chain = " -> ".join(str(p.relative_to(target)) for p in cyc)
        members = [str(p.relative_to(target)) for p in cyc[:-1]]
        findings.append(
            {
                "check_id": "A2",
                "severity": "BLOCKER",
                "file": next((m for m in members if changed and m in changed), members[0]),
                "line": 1,
                "message": f"Circular dependency detected: {rel_chain}",
            }
        )

    outside_change: list[dict[str, Any]] = []
    if changed is not None:
        outside_change = [item for item in findings if item["file"] not in changed]
        findings = [item for item in findings if item["file"] in changed]

    blockers = sum(1 for item in findings if item["severity"] == "BLOCKER")
    highs = sum(1 for item in findings if item["severity"] == "HIGH")
    if not source_files:
        overall_status = "NOT_ANALYZED"
    elif blockers > 0:
        overall_status = "FAIL"
    elif highs > 0:
        overall_status = "WARN"
    else:
        overall_status = "PASS"

    res: dict[str, Any] = {
        "target": str(target),
        "files_scanned": len(source_files),
        "not_analyzed": dict(not_analyzed),
        "overall_status": overall_status,
        "summary": {"blocker": blockers, "high": highs, "total": len(findings)},
        "findings": findings,
    }
    if changed is not None:
        res["changed_since"] = changed_since
        res["findings_outside_change"] = outside_change
    return res
