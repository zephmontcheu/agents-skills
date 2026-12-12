#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6.0"]
# ///
"""
Skill Packager - Creates a distributable .skill file of a skill folder.

Usage:
    uv run scripts/package_skill.py <path/to/skill-folder> [output-directory] [--mode extended|strict] [--security-audit]
"""

from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from scripts.quick_validate import validate_skill  # noqa: E402
from scripts.security_audit import audit_skill  # noqa: E402
from scripts.utils import (  # noqa: E402
    find_bundle_symlinks,
    is_path_excluded,
    iter_skill_bundle_files,
)


def should_exclude(rel_path: Path, ignore_patterns: list[str] | None = None) -> bool:
    """Check if a path should be excluded from packaging."""
    return is_path_excluded(rel_path, ignore_patterns=ignore_patterns)


def package_skill(
    skill_path: str | Path,
    output_dir: str | Path | None = None,
    mode: str = "extended",
    security_audit: bool = False,
) -> Path | None:
    """Package a skill folder into a .skill file.

    Returns Path to the created .skill file, or None on validation/security/IO error.
    """
    skill_dir = Path(skill_path).resolve()

    if not skill_dir.exists():
        print(f"Error: Skill folder not found: {skill_dir}", file=sys.stderr)
        return None
    if not skill_dir.is_dir():
        print(f"Error: Path is not a directory: {skill_dir}", file=sys.stderr)
        return None

    skill_md = skill_dir / "SKILL.md"
    if not skill_md.exists():
        print(f"Error: SKILL.md not found in {skill_dir}", file=sys.stderr)
        return None

    print(f"Validating skill ({mode} mode)...")
    valid, message = validate_skill(skill_dir, mode=mode)
    if not valid:
        print(f"Validation failed: {message}", file=sys.stderr)
        return None
    print(f"Validation passed: {message}\n")

    if security_audit:
        print("Running security audit...")
        audit_res = audit_skill(skill_dir, fail_on="high")
        if not audit_res["passed"]:
            s = audit_res["summary"]
            print(
                f"Security audit failed (risk_score={audit_res['risk_score']}, "
                f"critical={s['critical']}, high={s['high']}). Aborting package.",
                file=sys.stderr,
            )
            for finding in audit_res["findings"]:
                print(
                    f"  [{finding['severity'].upper()}] {finding['id']} "
                    f"{finding['file']}:{finding['line']} - {finding['message']}",
                    file=sys.stderr,
                )
            return None
        print(f"Security audit passed (risk_score={audit_res['risk_score']}).\n")

    skill_name = skill_dir.name
    symlinks = find_bundle_symlinks(skill_dir)
    if symlinks:
        for sym_path, reason in symlinks:
            print(f"Error: Refusing to package symlink ({sym_path}): {reason}", file=sys.stderr)
        return None

    if output_dir:
        output_path = Path(output_dir).resolve()
        output_path.mkdir(parents=True, exist_ok=True)
    else:
        output_path = Path.cwd()

    skill_filename = output_path / f"{skill_name}.skill"

    try:
        bundle_files = iter_skill_bundle_files(skill_dir)
        with zipfile.ZipFile(skill_filename, "w", zipfile.ZIP_DEFLATED) as zipf:
            for file_path in bundle_files:
                rel_to_skill = file_path.relative_to(skill_dir)
                arcname = Path(skill_name) / rel_to_skill
                zipf.write(file_path, arcname)
                print(f"  Added: {arcname}")

        print(f"\nSuccessfully packaged skill to: {skill_filename}")
        return skill_filename
    except Exception as exc:
        print(f"Error creating .skill file: {exc}", file=sys.stderr)
        return None


def main() -> None:
    parser = argparse.ArgumentParser(description="Package a skill folder into a .skill archive")
    parser.add_argument("skill_folder", help="Path to the skill folder")
    parser.add_argument("output_dir", nargs="?", default=None, help="Optional output directory")
    parser.add_argument(
        "--mode",
        choices=["extended", "strict"],
        default="extended",
        help="Validation mode before packaging (default: extended)",
    )
    parser.add_argument(
        "--security-audit",
        action="store_true",
        help="Run security audit (fail on high/critical) before packaging",
    )
    args = parser.parse_args()

    print(f"Packaging skill: {args.skill_folder}")
    if args.output_dir:
        print(f"Output directory: {args.output_dir}")
    print()

    result = package_skill(
        args.skill_folder,
        args.output_dir,
        mode=args.mode,
        security_audit=args.security_audit,
    )
    sys.exit(0 if result else 1)


if __name__ == "__main__":
    main()
