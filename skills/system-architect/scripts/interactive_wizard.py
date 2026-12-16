#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Step-by-step interactive browser wizard for system-architect (--interactive).

Serves a local single-page wizard on 127.0.0.1, auto-saves progressive section
choices to decisions.json, and exits cleanly once finalized (or runs in
--serve-only / --static mode). Uses Python 3.10+ standard library only.
"""

from __future__ import annotations

import argparse
import datetime as dt
import functools
import hashlib
import hmac
import http.server
import json
import os
import secrets
import subprocess
import sys
import threading
import urllib.parse
import webbrowser
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))  # also works when loaded by file path

from repo_scan import checked_path, cmd_scan  # noqa: E402

MAX_PAYLOAD_BYTES = 2_000_000


def _safe_json_for_html(obj: Any) -> str:
    raw = json.dumps(obj, ensure_ascii=False)
    return raw.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def _load_template_html() -> str:
    tpl_path = Path(__file__).resolve().parent.parent / "assets" / "wizard.html"
    if not tpl_path.is_file():
        raise FileNotFoundError(f"Wizard HTML template not found: {tpl_path}")
    return tpl_path.read_text(encoding="utf-8")


def render_wizard_html(
    session: dict[str, Any],
    initial_state: dict[str, Any] | None = None,
    static_mode: bool = False,
) -> str:
    state_obj = dict(initial_state or {"status": "in_progress", "answers": {}, "notes": {}, "custom_inputs": {}})
    if static_mode:
        state_obj["static_mode"] = True
    html = _load_template_html()
    html = html.replace("__SESSION_JSON__", _safe_json_for_html(session))
    html = html.replace("__INITIAL_STATE_JSON__", _safe_json_for_html(state_obj))
    return html


def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.unlink(missing_ok=True)  # a leftover, or a symlink planted at this predictable name
    with tmp_path.open("x", encoding="utf-8") as handle:
        handle.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    tmp_path.replace(path)


def _is_wsl2() -> bool:
    if os.environ.get("WSL_DISTRO_NAME"):
        return True
    try:
        return "microsoft" in Path("/proc/version").read_text(encoding="utf-8", errors="ignore").lower()
    except OSError:
        return False


def _open_browser(url: str) -> None:
    try:
        if _is_wsl2():
            win_cwd = Path("/mnt/c") if Path("/mnt/c").is_dir() else Path.cwd()
            subprocess.Popen(
                ["powershell.exe", "-NoProfile", "-Command", f"Start-Process '{url}'"],
                cwd=str(win_cwd),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return
        webbrowser.open(url)
    except OSError:
        pass


def _load_presets() -> dict[str, Any]:
    """Preset sections and their per-level explanations; parsed anew each time because sessions modify them."""
    path = Path(__file__).resolve().parent.parent / "assets" / "wizard-presets.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _enrich_level_metadata(session: dict[str, Any]) -> dict[str, Any]:
    presets = _load_presets()
    for sec in session.get("sections", []):
        smeta = presets["section_level_meta"].get(sec.get("id", ""), {})
        if smeta:
            sec.setdefault("beginner_intro", smeta["beginner_intro"])
            sec.setdefault("what_breaks_if_skipped", smeta["what_breaks_if_skipped"])
            sec.setdefault("glossary", smeta["glossary"])
        for q in sec.get("questions", []):
            for opt in q.get("options", []):
                ometa = presets["option_level_explanations"].get(opt.get("value", ""))
                if ometa and "explanations" not in opt:
                    opt["explanations"] = dict(ometa)
                elif "explanations" not in opt:
                    base = opt.get("deep_explanation") or opt.get("summary") or ""
                    opt["explanations"] = {"beginner": base, "medium": base, "expert": base}
    return session


def build_preset_session(
    preset: str,
    title: str = "Architecture Session",
    tier: str = "mvp",
    domain: str = "both",
    level: str = "medium",
    repo_summary: dict[str, Any] | None = None,
) -> dict[str, Any]:
    sections = _load_presets()["presets"][preset]
    if preset == "blueprint":
        tier_question = next(q for s in sections for q in s["questions"] if q["id"] == "target_tier")
        tier_question["default"] = tier
        for opt in tier_question["options"]:
            opt["recommended"] = opt["value"] == tier
        if domain == "saas":
            sections = [s for s in sections if s["id"] != "ai_architecture"]

    session_obj = {
        "title": title,
        "subtitle": f"Interactive {preset} studio ({tier} / {domain})",
        "mode": preset,
        "tier": tier,
        "domain": domain,
        "level": level,
        "repo_summary": repo_summary or {},
        "sections": sections,
    }
    return _enrich_level_metadata(session_obj)


class _WizardHandler(http.server.BaseHTTPRequestHandler):
    def __init__(
        self,
        *args: Any,
        session: dict[str, Any],
        output_path: Path,
        token: str,
        state_lock: threading.Lock,
        current_decisions: dict[str, Any],
        complete_event: threading.Event,
        serve_only: bool,
        **kwargs: Any,
    ) -> None:
        self.session = session
        self.output_path = output_path
        self.token = token
        self.state_lock = state_lock
        self.current_decisions = current_decisions
        self.complete_event = complete_event
        self.serve_only = serve_only
        super().__init__(*args, **kwargs)

    def _send_bytes(self, status: int, content_type: str, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        self._send_bytes(status, "application/json; charset=utf-8", json.dumps(payload).encode("utf-8"))

    def _is_own_page(self) -> bool:
        """Accept only the page opened from the printed URL: the agent trusts what is saved here.

        The token keeps out other programs and users of this machine. The Host check stops DNS
        rebinding, and a cross-site POST carries a foreign Origin.
        """
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        supplied = self.headers.get("X-Wizard-Token") or query.get("token", [""])[0]
        if not hmac.compare_digest(supplied.encode("utf-8"), self.token.encode("utf-8")):
            return False
        port = self.server.server_address[1]
        host = self.headers.get("Host", "")
        if host not in (f"127.0.0.1:{port}", f"localhost:{port}"):
            return False
        if self.command == "GET":
            return True
        is_json = self.headers.get_content_type() == "application/json"
        return is_json and self.headers.get("Origin", f"http://{host}") == f"http://{host}"

    def do_GET(self) -> None:
        if not self._is_own_page():
            self._send_json(403, {"error": "Forbidden: open the full URL printed by the wizard"})
            return
        if self.path == "/" or self.path.startswith("/?"):
            with self.state_lock:
                snapshot = dict(self.current_decisions)
            html = render_wizard_html(self.session, snapshot, static_mode=False).encode("utf-8")
            self._send_bytes(200, "text/html; charset=utf-8", html)
            return
        if self.path == "/api/state":
            with self.state_lock:
                payload = {"session": self.session, "decisions": dict(self.current_decisions)}
            self._send_json(200, payload)
            return
        self._send_json(404, {"error": "Not found"})

    def do_POST(self) -> None:
        if not self._is_own_page():
            self._send_json(403, {"error": "Forbidden: open the full URL printed by the wizard"})
            return
        if self.path not in ("/api/save", "/api/complete"):
            self._send_json(404, {"error": "Not found"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send_json(400, {"error": "Invalid Content-Length"})
            return
        if length < 0 or length > MAX_PAYLOAD_BYTES:
            self._send_json(413, {"error": "Payload too large"})
            return
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            self._send_json(400, {"error": f"Invalid JSON: {exc}"})
            return
        if not isinstance(data, dict) or not isinstance(data.get("answers"), dict):
            self._send_json(400, {"error": "Expected JSON object with 'answers' object"})
            return

        is_complete = self.path == "/api/complete"
        now_iso = dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")
        record = {
            "session_id": _session_id(self.session),
            "status": "completed" if is_complete else "in_progress",
            "completed_at": now_iso if is_complete else None,
            "title": str(data.get("title") or self.session.get("title") or "Architecture Session"),
            "mode": str(data.get("mode") or self.session.get("mode") or "blueprint"),
            "tier": str(data.get("tier") or self.session.get("tier") or "mvp"),
            "domain": str(data.get("domain") or self.session.get("domain") or "both"),
            "level": str(data.get("level") or self.session.get("level") or "medium"),
            "answers": data["answers"],
            "answer_sources": data.get("answer_sources") if isinstance(data.get("answer_sources"), dict) else {},
            "custom_inputs": data.get("custom_inputs") if isinstance(data.get("custom_inputs"), dict) else {},
            "notes": data.get("notes") if isinstance(data.get("notes"), dict) else {},
            "skipped_sections": data.get("skipped_sections") if isinstance(data.get("skipped_sections"), list) else [],
        }

        with self.state_lock:
            self.current_decisions.clear()
            self.current_decisions.update(record)
            _atomic_write_json(self.output_path, record)

        self._send_json(200, {"ok": True, "output": str(self.output_path), "status": record["status"]})
        if is_complete and not self.serve_only:
            self.complete_event.set()

    def log_message(self, format: str, *args: object) -> None:
        pass


def _session_id(session: dict[str, Any]) -> str:
    """Same questions about the same project: same id. The explanation level and repo scan may differ."""
    identity = {k: session.get(k) for k in ("title", "mode", "tier", "domain", "sections")}
    return hashlib.sha256(json.dumps(identity, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def _resume_or_start(session: dict[str, Any], output_path: Path) -> dict[str, Any]:
    """Resume this session if it was interrupted; otherwise set any older file aside and start empty."""
    if output_path.is_file():
        try:
            saved = json.loads(output_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            saved = None
        if (
            isinstance(saved, dict)
            and saved.get("status") == "in_progress"
            and saved.get("session_id") == _session_id(session)
        ):
            return saved
        stamp = dt.datetime.now().strftime("%Y%m%dT%H%M%S%f")
        output_path.replace(output_path.with_name(f"{output_path.stem}.{stamp}.bak{output_path.suffix}"))
    fresh: dict[str, Any] = {
        "session_id": _session_id(session),
        "status": "in_progress",
        "completed_at": None,
        "title": str(session.get("title") or "Architecture Session"),
        "level": str(session.get("level") or "medium"),
        "answers": {},
        "answer_sources": {},
        "custom_inputs": {},
        "notes": {},
    }
    _atomic_write_json(output_path, fresh)
    return fresh


def start_wizard_server(
    session: dict[str, Any],
    output_path: Path,
    token: str,
    port: int = 3120,
    serve_only: bool = False,
) -> tuple[http.server.HTTPServer, threading.Event, int]:
    initial = _resume_or_start(session, output_path)
    state_lock = threading.Lock()
    complete_event = threading.Event()
    handler_cls = functools.partial(
        _WizardHandler,
        session=session,
        output_path=output_path,
        token=token,
        state_lock=state_lock,
        current_decisions=initial,
        complete_event=complete_event,
        serve_only=serve_only,
    )

    try:
        server = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler_cls)
    except OSError:
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)

    actual_port = int(server.server_address[1])
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, complete_event, actual_port


def resolve_level(args: argparse.Namespace, explicit_only: bool = False) -> str | None:
    if getattr(args, "beginner", False) or getattr(args, "debutant", False):
        return "beginner"
    if getattr(args, "expert", False):
        return "expert"
    if getattr(args, "medium", False) or getattr(args, "intermediaire", False):
        return "medium"
    if getattr(args, "level", None):
        return str(args.level)
    return None if explicit_only else "medium"


def _load_session_from_args(args: argparse.Namespace) -> dict[str, Any]:
    explicit_level = resolve_level(args, explicit_only=True)
    level = explicit_level or "medium"
    if args.session:
        session_path = Path(args.session).resolve()
        if not session_path.is_file():
            raise FileNotFoundError(f"Session file not found: {session_path}")
        data = json.loads(session_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("sections"), list):
            raise ValueError("session.json must be a JSON object with a 'sections' array")
        if explicit_level is not None:
            data["level"] = explicit_level
        else:
            data.setdefault("level", "medium")
        return _enrich_level_metadata(data)

    repo_summary: dict[str, Any] | None = None
    if args.target:
        try:
            repo_summary = cmd_scan(Path(args.target))
        except Exception:
            repo_summary = None

    return build_preset_session(
        preset=args.preset or "blueprint",
        title=args.title,
        tier=args.tier,
        domain=args.domain,
        level=level,
        repo_summary=repo_summary,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Interactive browser wizard for system-architect")
    parser.add_argument("--session", help="Path to tailored session.json")
    parser.add_argument("--preset", choices=["blueprint", "decide", "guard"], default="blueprint", help="Built-in preset if --session is omitted")
    parser.add_argument("--title", default="Architecture Session", help="Session title for presets")
    parser.add_argument("--tier", choices=["mvp", "growth", "scale"], default="mvp", help="Target tier for presets")
    parser.add_argument("--domain", choices=["saas", "ai", "both"], default="both", help="Target domain for presets")
    parser.add_argument("--level", choices=["beginner", "medium", "expert"], default=None, help="Explanation depth level (default: medium)")
    parser.add_argument("--beginner", "--debutant", action="store_true", help="Shorthand for --level beginner")
    parser.add_argument("--medium", "--intermediaire", action="store_true", help="Shorthand for --level medium")
    parser.add_argument("--expert", action="store_true", help="Shorthand for --level expert")
    parser.add_argument("--target", help="Optional repository path to scan for preset context")
    parser.add_argument("--output", default=".architecture-wizard/decisions.json", help="Output path for decisions.json")
    parser.add_argument("--port", type=int, default=3120, help="Local port (default: 3120)")
    parser.add_argument("--no-open", action="store_true", help="Do not automatically launch a browser")
    parser.add_argument("--serve-only", action="store_true", help="Keep server running after Finalize")
    parser.add_argument("--timeout", type=int, default=1800, help="Max wait seconds for completion (default: 1800)")
    parser.add_argument("--static", help="Write standalone offline HTML to this path and exit")
    parser.add_argument("--print-schema", action="store_true", help="Print example session.json schema and exit")
    args = parser.parse_args(argv)

    if args.print_schema:
        print(json.dumps(build_preset_session("blueprint", title="Example SaaS + AI"), indent=2))
        return 0

    try:
        session = _load_session_from_args(args)
    except Exception as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1

    if args.static:
        try:
            out_html = checked_path(Path.cwd(), args.static, allow_outside=True)
        except ValueError as exc:
            print(json.dumps({"error": str(exc)}), file=sys.stderr)
            return 1
        out_html.parent.mkdir(parents=True, exist_ok=True)
        out_html.write_text(render_wizard_html(session, static_mode=True), encoding="utf-8")
        print(json.dumps({"static_html": str(out_html)}, indent=2))
        return 0

    try:
        output_path = checked_path(Path.cwd(), args.output, allow_outside=True)
    except ValueError as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1
    token = secrets.token_urlsafe(32)
    server, complete_event, actual_port = start_wizard_server(
        session=session,
        output_path=output_path,
        token=token,
        port=args.port,
        serve_only=args.serve_only,
    )
    url = f"http://127.0.0.1:{actual_port}/?token={token}"
    print(json.dumps({"url": url, "output": str(output_path), "serve_only": args.serve_only}), flush=True)

    if not args.no_open:
        _open_browser(url)

    try:
        if args.serve_only:
            complete_event.wait()
        else:
            finished = complete_event.wait(timeout=max(1, args.timeout))
            if not finished:
                print(json.dumps({"error": "Timed out waiting for wizard completion"}), file=sys.stderr)
                server.shutdown()
                server.server_close()
                return 1
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
        server.server_close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
