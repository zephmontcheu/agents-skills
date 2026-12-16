"""Self-check for system-architect's interactive browser wizard. Run: python3 tests/test_interactive_wizard.py"""

from __future__ import annotations

import importlib.util
import json
import socket
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path

WIZARD_PATH = (
    Path(__file__).resolve().parent.parent
    / "skills"
    / "system-architect"
    / "scripts"
    / "interactive_wizard.py"
)
SPEC = importlib.util.spec_from_file_location("interactive_wizard", WIZARD_PATH)
assert SPEC is not None and SPEC.loader is not None
wizard = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(wizard)

TOKEN = "test-token"


def build_opener() -> urllib.request.OpenerDirector:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    opener.addheaders = [("X-Wizard-Token", TOKEN)]
    return opener


class TestInteractiveWizard(unittest.TestCase):
    def test_presets_have_valid_sections_and_options(self) -> None:
        for preset in ("blueprint", "decide", "guard"):
            session = wizard.build_preset_session(preset, title="Test App", tier="growth", domain="both")
            self.assertEqual(session["mode"], preset)
            self.assertTrue(len(session["sections"]) >= 3, preset)
            for sec in session["sections"]:
                self.assertIn("id", sec)
                self.assertIn("title", sec)
                self.assertTrue(sec.get("mental_model"), f"{preset}:{sec['id']} missing mental_model")
                self.assertTrue(sec.get("beginner_intro"), f"{preset}:{sec['id']} missing beginner_intro")
                self.assertTrue(sec.get("what_breaks_if_skipped"), f"{preset}:{sec['id']} missing what_breaks_if_skipped")
                self.assertTrue(len(sec.get("glossary", [])) >= 1, f"{preset}:{sec['id']} missing glossary")
                self.assertTrue(len(sec["questions"]) >= 1)
                for q in sec["questions"]:
                    self.assertIn("id", q)
                    self.assertTrue(len(q.get("options", [])) >= 2)
                    if q["type"] == "single":
                        for opt in q["options"]:
                            exp = opt.get("explanations", {})
                            self.assertTrue(exp.get("beginner"), f"{opt['value']} missing beginner explanation")
                            self.assertTrue(exp.get("medium"), f"{opt['value']} missing medium explanation")
                            self.assertTrue(exp.get("expert"), f"{opt['value']} missing expert explanation")

    def test_level_flag_resolution(self) -> None:
        import argparse
        self.assertEqual(wizard.resolve_level(argparse.Namespace(beginner=True)), "beginner")
        self.assertEqual(wizard.resolve_level(argparse.Namespace(debutant=True)), "beginner")
        self.assertEqual(wizard.resolve_level(argparse.Namespace(expert=True)), "expert")
        self.assertEqual(wizard.resolve_level(argparse.Namespace(medium=True)), "medium")
        self.assertEqual(wizard.resolve_level(argparse.Namespace(level="expert")), "expert")
        self.assertEqual(wizard.resolve_level(argparse.Namespace()), "medium")

        bp = wizard.build_preset_session("blueprint", domain="both")
        topo_opts = bp["sections"][1]["questions"][0]["options"]
        for opt in topo_opts:
            self.assertIn("diagram_spec", opt)
            self.assertEqual(opt["diagram_spec"]["kind"], "flow")
            self.assertTrue(len(opt["when_to_choose"]) >= 1)
            self.assertTrue(len(opt["when_to_avoid"]) >= 1)
            self.assertTrue(opt.get("concrete_example"))

        ai_sec = next(s for s in bp["sections"] if s["id"] == "ai_architecture")
        self.assertEqual(ai_sec["diagram_spec"]["kind"], "kv_cache")

        saas_only = wizard.build_preset_session("blueprint", domain="saas")
        self.assertFalse(any(s["id"] == "ai_architecture" for s in saas_only["sections"]))

    def test_wizard_html_unslop_hygiene(self) -> None:
        html = (WIZARD_PATH.parent.parent / "assets" / "wizard.html").read_text(encoding="utf-8")
        self.assertNotIn("innerHTML", html)
        self.assertNotIn("radial-gradient", html)
        self.assertNotIn("text-transform: uppercase", html)
        self.assertIn('input.addEventListener("click"', html)
        self.assertIn("visitedSections", html)

    def test_session_level_cli_override_and_stale_completed_reset(self) -> None:
        import argparse
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sess_path = root / "session.json"
            sess_path.write_text(
                json.dumps(wizard.build_preset_session("decide", level="medium")),
                encoding="utf-8",
            )
            args = argparse.Namespace(
                session=str(sess_path),
                preset="decide",
                title="T",
                tier="mvp",
                domain="saas",
                target=None,
                beginner=True,
                debutant=False,
                medium=False,
                intermediaire=False,
                expert=False,
                level=None,
            )
            loaded = wizard._load_session_from_args(args)
            self.assertEqual(loaded["level"], "beginner")

            out_path = root / "decisions.json"
            out_path.write_text(
                json.dumps({"status": "completed", "completed_at": "2026-01-01T00:00:00Z", "answers": {"door_type": "one_way"}}),
                encoding="utf-8",
            )
            server, _evt, port = wizard.start_wizard_server(loaded, out_path, TOKEN, port=0)
            opener = build_opener()
            try:
                with opener.open(f"http://127.0.0.1:{port}/api/state") as resp:
                    st = json.loads(resp.read().decode("utf-8"))
                    self.assertEqual(st["decisions"]["status"], "in_progress")
                    self.assertIsNone(st["decisions"]["completed_at"])
            finally:
                server.shutdown()
                server.server_close()

    def test_all_preset_options_have_distinct_level_explanations(self) -> None:
        for preset in ("blueprint", "decide", "guard"):
            sess = wizard.build_preset_session(preset, domain="both")
            for sec in sess["sections"]:
                for q in sec["questions"]:
                    for opt in q["options"]:
                        exp = opt["explanations"]
                        self.assertNotEqual(exp["beginner"], exp["expert"], f"{preset}:{opt['value']} identical beginner/expert")

    def test_static_html_escapes_script_breakout(self) -> None:
        session = wizard.build_preset_session(
            "decide",
            title='Evil </script><script>alert("xss")</script>',
            tier="mvp",
            domain="saas",
        )
        html = wizard.render_wizard_html(session, static_mode=True)
        self.assertNotIn('</script><script>alert("xss")</script>', html)
        self.assertIn("\\u003c/script\\u003e", html)
        self.assertIn('"static_mode": true', html)

    def test_live_server_save_invalid_and_complete(self) -> None:
        session = wizard.build_preset_session("decide", title="Server Test", tier="mvp", domain="saas")
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "decisions.json"
            server, complete_event, port = wizard.start_wizard_server(
                session=session,
                output_path=out_path,
                token=TOKEN,
                port=0,
                serve_only=False,
            )
            base_url = f"http://127.0.0.1:{port}"
            opener = build_opener()
            try:
                # 1. GET /
                with opener.open(f"{base_url}/") as resp:
                    self.assertEqual(resp.status, 200)
                    body = resp.read().decode("utf-8")
                    self.assertIn("Server Test", body)
                    self.assertIn("Finalize & Send to Agent", body)

                # 2. GET /api/state
                with opener.open(f"{base_url}/api/state") as resp:
                    self.assertEqual(resp.status, 200)
                    state_data = json.loads(resp.read().decode("utf-8"))
                    self.assertEqual(state_data["session"]["title"], "Server Test")
                    self.assertEqual(state_data["decisions"]["status"], "in_progress")

                # 3. POST /api/save
                req = urllib.request.Request(
                    f"{base_url}/api/save",
                    data=json.dumps(
                        {"level": "beginner", "answers": {"door_type": "one_way"}, "notes": {"context_door": "Note 1"}}
                    ).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with opener.open(req) as resp:
                    self.assertEqual(resp.status, 200)
                saved = json.loads(out_path.read_text(encoding="utf-8"))
                self.assertEqual(saved["status"], "in_progress")
                self.assertEqual(saved["level"], "beginner")
                self.assertEqual(saved["answers"]["door_type"], "one_way")

                # 4. POST /api/save with invalid JSON -> 400
                bad_req = urllib.request.Request(
                    f"{base_url}/api/save",
                    data=b"{not-json",
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    opener.open(bad_req)
                self.assertEqual(ctx.exception.code, 400)

                # 5. POST /api/complete
                fin_req = urllib.request.Request(
                    f"{base_url}/api/complete",
                    data=json.dumps(
                        {
                            "level": "expert",
                            "answers": {"door_type": "one_way", "chosen_option": "option_a"},
                            "notes": {"options_tradeoffs": "Keep monolith"},
                        }
                    ).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with opener.open(fin_req) as resp:
                    self.assertEqual(resp.status, 200)
                self.assertTrue(complete_event.wait(timeout=2.0))
                final_data = json.loads(out_path.read_text(encoding="utf-8"))
                self.assertEqual(final_data["status"], "completed")
                self.assertEqual(final_data["level"], "expert")
                self.assertIsNotNone(final_data["completed_at"])
                self.assertEqual(final_data["answers"]["chosen_option"], "option_a")
            finally:
                server.shutdown()
                server.server_close()


class RunningWizard:
    """A live wizard server on a free port, plus small HTTP helpers."""

    def __init__(self, session: dict, out_path: Path) -> None:
        self.server, self.complete_event, self.port = wizard.start_wizard_server(session, out_path, TOKEN, port=0)
        self.opener = build_opener()

    def __enter__(self) -> "RunningWizard":
        return self

    def __exit__(self, *exc: object) -> None:
        self.server.shutdown()
        self.server.server_close()

    def request(self, path: str, body: dict | None = None, **headers: str) -> tuple[int, str, dict]:
        data = None if body is None else json.dumps(body).encode("utf-8")
        hdrs = {"Content-Type": "application/json"} if body is not None else {}
        hdrs.update({k.replace("_", "-"): v for k, v in headers.items()})
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data, headers=hdrs)
        try:
            with self.opener.open(req) as resp:
                return resp.status, resp.read().decode("utf-8"), dict(resp.headers)
        except urllib.error.HTTPError as err:
            return err.code, err.read().decode("utf-8"), dict(err.headers)

    def decisions(self) -> dict:
        return json.loads(self.request("/api/state")[1])["decisions"]


class TestWizardSessions(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name) / "decisions.json"
        self.session = wizard.build_preset_session("decide", title="New project", domain="saas")

    def on_disk(self) -> dict:
        return json.loads(self.out.read_text(encoding="utf-8"))

    def backups(self) -> list[Path]:
        return [p for p in self.out.parent.iterdir() if p != self.out]

    def test_finished_session_is_set_aside_and_never_reused(self) -> None:
        old = {"status": "completed", "title": "Old project", "answers": {"door_type": "two_way"}}
        self.out.write_text(json.dumps(old), encoding="utf-8")
        with RunningWizard(self.session, self.out) as wiz:
            self.assertEqual(wiz.decisions()["answers"], {})
            # The agent may read the file at any time: it must not look finished.
            self.assertEqual(self.on_disk()["status"], "in_progress")
            self.assertEqual(self.on_disk()["answers"], {})
        self.assertEqual([json.loads(p.read_text(encoding="utf-8")) for p in self.backups()], [old])

    def test_finishing_then_restarting_the_same_session_starts_fresh(self) -> None:
        with RunningWizard(self.session, self.out) as wiz:
            wiz.request("/api/complete", {"answers": {"door_type": "two_way"}})
        with RunningWizard(self.session, self.out) as wiz:
            self.assertEqual(wiz.decisions()["answers"], {})
        self.assertEqual(len(self.backups()), 1)

    def test_interrupted_session_resumes(self) -> None:
        with RunningWizard(self.session, self.out) as wiz:
            wiz.request("/api/save", {"answers": {"door_type": "two_way"}, "answer_sources": {"door_type": "chosen"}})
        relaunched = wizard.build_preset_session("decide", title="New project", domain="saas")
        with RunningWizard(relaunched, self.out) as wiz:
            self.assertEqual(wiz.decisions()["answers"], {"door_type": "two_way"})
            self.assertEqual(wiz.decisions()["answer_sources"], {"door_type": "chosen"})
        self.assertEqual(self.backups(), [])

    def test_interrupted_session_is_not_mixed_into_another_one(self) -> None:
        with RunningWizard(self.session, self.out) as wiz:
            wiz.request("/api/save", {"answers": {"door_type": "two_way"}})
        other = wizard.build_preset_session("decide", title="Another project", domain="saas")
        with RunningWizard(other, self.out) as wiz:
            self.assertEqual(wiz.decisions()["answers"], {})
        self.assertEqual(len(self.backups()), 1)

    def test_answer_sources_reach_the_agent(self) -> None:
        sources = {"door_type": "chosen", "chosen_option": "default_unseen"}
        with RunningWizard(self.session, self.out) as wiz:
            wiz.request("/api/complete", {"answers": {"door_type": "one_way"}, "answer_sources": sources})
        self.assertEqual(self.on_disk()["answer_sources"], sources)


class TestWizardRequestOrigin(unittest.TestCase):
    BODY = {"answers": {"door_type": "injected"}}

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name) / "decisions.json"
        self.wiz = RunningWizard(wizard.build_preset_session("decide", domain="saas"), self.out)
        self.addCleanup(self.wiz.__exit__)

    def assert_rejected(self, **headers: str) -> None:
        for path in ("/api/save", "/api/complete"):
            self.assertEqual(self.wiz.request(path, self.BODY, **headers)[0], 403)
        self.assertEqual(self.wiz.decisions()["answers"], {})
        self.assertFalse(self.wiz.complete_event.is_set())

    def test_other_websites_cannot_write(self) -> None:
        self.assert_rejected(Origin="https://evil.example")
        self.assert_rejected(Origin="null")
        self.assert_rejected(Origin=f"http://127.0.0.1:{self.wiz.port + 1}")

    def test_form_style_posts_cannot_write(self) -> None:
        self.assert_rejected(Content_Type="text/plain")

    def test_rebound_host_names_can_neither_read_nor_write(self) -> None:
        host = f"evil.example:{self.wiz.port}"
        self.assert_rejected(Host=host, Origin=f"http://{host}")
        self.assertEqual(self.wiz.request("/", Host=host)[0], 403)
        self.assertEqual(self.wiz.request("/api/state", Host=host)[0], 403)

    def test_the_wizard_page_itself_can_write(self) -> None:
        for host in (f"127.0.0.1:{self.wiz.port}", f"localhost:{self.wiz.port}"):
            with self.subTest(host):
                status = self.wiz.request("/api/save", self.BODY, Host=host, Origin=f"http://{host}")[0]
                self.assertEqual(status, 200)

    def test_idle_connection_does_not_block_the_page(self) -> None:
        # Chrome opens spare connections ahead of time and sends nothing on them.
        with socket.create_connection(("127.0.0.1", self.wiz.port)):
            with self.wiz.opener.open(f"http://127.0.0.1:{self.wiz.port}/", timeout=3) as resp:
                self.assertEqual(resp.status, 200)

    def test_page_cannot_be_framed(self) -> None:
        self.assertIn("frame-ancestors 'none'", self.wiz.request("/")[2].get("Content-Security-Policy", ""))

    def test_every_request_needs_the_secret_token(self) -> None:
        for token in ("", "wrong"):
            with self.subTest(token):
                self.assert_rejected(X_Wizard_Token=token)
                for path in ("/", "/?token=wrong", "/api/state"):
                    status, body, _ = self.wiz.request(path, X_Wizard_Token=token)
                    self.assertEqual(status, 403)
                    self.assertNotIn(TOKEN, body)
        self.assertEqual(self.wiz.request(f"/?token={TOKEN}", X_Wizard_Token="")[0], 200)


class TestWizardCommand(unittest.TestCase):
    """Runs the real command from inside a repo that may ship hostile symlinks."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo, self.outside = Path(tmp.name) / "repo", Path(tmp.name) / "outside"
        self.repo.mkdir()
        self.outside.mkdir()
        self.victim = self.outside / "victim.txt"
        self.victim.write_text("original", encoding="utf-8")

    def start(self, *args: str) -> subprocess.Popen:
        cmd = [sys.executable, str(WIZARD_PATH), "--preset", "decide", "--no-open", "--port", "0", "--timeout", "20", *args]
        proc = subprocess.Popen(cmd, cwd=self.repo, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(proc.communicate)
        self.addCleanup(proc.kill)
        return proc

    def assert_refused(self, *args: str) -> None:
        proc = self.start(*args)
        _, err = proc.communicate(timeout=10)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("symlink", err)
        self.assertEqual([p.name for p in self.outside.iterdir()], ["victim.txt"])
        self.assertEqual(self.victim.read_text(encoding="utf-8"), "original")

    def test_printed_url_opens_the_wizard(self) -> None:
        url = json.loads(self.start().stdout.readline())["url"]
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(url) as resp:
            self.assertEqual(resp.status, 200)
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            opener.open(url.split("?")[0])
        self.assertEqual(ctx.exception.code, 403)

    def test_symlinked_output_file_is_refused(self) -> None:
        (self.repo / ".architecture-wizard").mkdir()
        (self.repo / ".architecture-wizard/decisions.json").symlink_to(self.victim)
        self.assert_refused()
        self.assert_refused("--output", str(self.repo / ".architecture-wizard/decisions.json"))

    def test_symlinked_output_folder_is_refused(self) -> None:
        (self.repo / ".architecture-wizard").symlink_to(self.outside)
        self.assert_refused()

    def test_symlinked_static_page_is_refused(self) -> None:
        (self.repo / "wizard.html").symlink_to(self.victim)
        self.assert_refused("--static", "wizard.html")

    def test_symlinked_temporary_file_is_not_followed(self) -> None:
        (self.repo / ".architecture-wizard").mkdir()
        (self.repo / ".architecture-wizard/decisions.json.tmp").symlink_to(self.victim)
        self.start().stdout.readline()
        self.assertEqual(self.victim.read_text(encoding="utf-8"), "original")
        saved = self.repo / ".architecture-wizard/decisions.json"
        self.assertEqual(json.loads(saved.read_text(encoding="utf-8"))["status"], "in_progress")


if __name__ == "__main__":
    unittest.main(verbosity=2)
