"""Exercise Rewind on real classification output from temporary fictional journals."""

from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import hierarchical_classifier as hc
import classification_review_dashboard as dashboard
import rewind
import rewind_export
from process_lock import VaultProcessLock


RULES = """| Level 1 | Level 2 | Level 3 | Level 4 | Level 5 | Keywords |
| --- | --- | --- | --- | --- | --- |
| Projects | Alpha | | | | |
| | Alpha Beta | | | | |
| | Beta | | | | automatic-tag |
| Diary | Family | | | | |
| Notes | Books | Fiction | | | novel-key |
| | | History | | | past-key |
"""


class RewindTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.vault = self.new_workspace("Vault One")
        self.daily = self.vault / "Daily_Logs"
        self.state = self.vault / "scripts"
        self.policy = self.state / ".runtime" / "rewind.json"
        self.index = self.state / "organizer_metadata.json"
        env = patch.dict(os.environ, LOG2TOPIC_WORKSPACE=str(self.vault))
        env.start()
        self.addCleanup(env.stop)

    def new_workspace(self, name):
        vault = self.base / name
        (vault / "Daily_Logs").mkdir(parents=True)
        (vault / "Classification_Rules.md").write_text(RULES, encoding="utf-8")
        return vault

    def journal(self, name="2024-02-29.md", topic="Alpha", body="Sample text."):
        path = self.daily / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(f"# Projects\n## {topic}\n{body}\n", encoding="utf-8")
        return path

    def update(self, *extra):
        with redirect_stdout(StringIO()) as log:
            rc = hc._main_unlocked(["--production", "--output-dir", "Subject",
                                    "--review-dir", "Topic_Reviews", "--metadata-file",
                                    "organizer_metadata.json", *extra], vault_dir=str(self.vault))
        self.assertEqual(rc, 0, log.getvalue()[:800])

    def cli(self, *args, code=0):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = rewind.main(args)
        self.assertEqual(rc, code, err.getvalue())
        if code:
            self.assertEqual(out.getvalue(), "")
            return err.getvalue()
        return json.loads(out.getvalue())

    def test_default_status_and_preview_do_not_initialize_or_collect(self):
        for action in ("status", "preview"):
            p = subprocess.run([sys.executable, "-B", str(ROOT / "log2topic.py"), "rewind", action],
                               capture_output=True, text=True, timeout=20)
            self.assertEqual(p.returncode, 0, p.stderr)
            data = json.loads(p.stdout)
            self.assertEqual(data.get("eligible", data.get("include")), 0 if action == "preview" else [])
        self.assertFalse(self.state.exists())
        self.assertFalse((self.vault / "attachments").exists())
        self.assertEqual(list(self.daily.iterdir()), [])

    def test_public_cli_roundtrip_with_unicode(self):
        self.journal("2024-03-20 기록.md")
        self.update()

        def run(*args):
            p = subprocess.run([sys.executable, "-B", str(ROOT / "log2topic.py"), "rewind", *args],
                               capture_output=True, encoding="utf-8", timeout=20,
                               env=dict(os.environ, PYTHONIOENCODING="utf-8"))
            self.assertEqual(p.returncode, 0, p.stderr)
            return json.loads(p.stdout)

        self.assertTrue(run("include", "--topic", "Projects/Alpha")["enabled"])
        self.assertEqual(run("preview"), {"eligible": 1})
        report = run("stats", "--period", "2024-Q1", "--depth", "1", "--limit", "1")
        alias = subprocess.check_output(
            [sys.executable, "-B", str(ROOT / "log2topic.py"), "recap", "--period", "2024-Q1",
             "--depth", "1", "--limit", "1"], timeout=20)
        self.assertEqual(json.loads(alias), report)
        self.assertEqual(report["topics"][0]["topic"], "Projects")
        self.assertEqual(report["counts"], {"2024-01": 0, "2024-02": 0, "2024-03": 1})
        rel = "Daily_Logs/2024-03-20 기록.md"
        run("exclude", "--file", rel)
        self.assertEqual(run("status")["files"], [rel])
        self.assertEqual(run("preview", "--entries"), {"eligible": 0, "entries": []})
        self.assertEqual(run("stats", "--period", "2024")["topics"], [])

    def test_stats_disabled_and_invalid_arguments_do_not_create_state(self):
        self.assertEqual(self.cli("stats", "--period", "2024")["record_count"], 0)
        for args in ([], ["--period", "2024-Q5"], ["--period", "2024", "--depth", "6"],
                     ["--period", "2024", "--limit", "0"], ["--period", "2024", "--entries"]):
            with self.subTest(args=args), redirect_stderr(StringIO()), self.assertRaises(SystemExit) as exc:
                rewind.main(["stats", *args])
            self.assertEqual(exc.exception.code, 2)
        self.assertFalse(self.state.exists())

    def test_stats_honor_all_exclusions_before_grouping_and_leave_no_artifacts(self):
        (self.daily / "hidden.png").write_bytes(b"fixture")
        self.journal("2024-02-25.md", body="#### Hidden heading\nHidden body\n![](hidden.png)")
        self.journal("2024-02-26.md", body="Category: Projects/Alpha, Diary/Family\nSample")
        self.journal("2024-02-27.md", body="An automatic-tag inside the entry.")
        self.journal("2024-02-28.md", "Alpha Beta")
        self.journal("2024-02-29.md")
        self.journal("undated.md")
        self.journal("2024-02-30.md")
        self.update()
        self.cli("include", "--topic", "Projects")
        self.cli("include", "--topic", "Diary")
        rows = self.cli("preview", "--entries")["entries"]
        self.assertEqual(len(rows), 5)
        self.cli("exclude", "--topic", "Diary/Family")
        self.cli("exclude", "--file", "Daily_Logs/2024-02-28.md")
        self.cli("exclude", "--id", rows[-1]["source_id"])

        def snapshot():
            return {p: p.read_bytes() for p in self.vault.rglob("*") if p.is_file()}

        before = snapshot()
        full = self.cli("stats", "--period", "2024-Q1")
        self.assertEqual(full["record_count"], 2)
        self.assertEqual([(t["topic"], t["record_count"], t["primary_count"]) for t in full["topics"]],
                         [("Projects/Alpha", 2, 2), ("Projects/Beta", 1, 0)])
        payload = json.dumps(full)
        self.assertNotRegex(payload, "Hidden|hidden|Daily_Logs|Diary|Family|Alpha Beta|source_id")
        for row in rows:
            self.assertNotIn(row["source_id"], payload)
        grouped = self.cli("stats", "--period", "2024-02", "--depth", "1")
        self.assertEqual(grouped["topics"][0]["record_count"], 2)
        self.assertEqual(before, snapshot())
        self.cli("exclude", "--topic", "Projects/Beta")
        self.assertEqual(self.cli("stats", "--period", "2024", "--depth", "1")["record_count"], 1)

    def test_stats_validate_only_in_period_sources_but_all_exclusion_rules(self):
        self.journal("2024-03-31.md")
        later = self.journal("2024-04-01.md")
        self.update()
        self.cli("include", "--topic", "Projects")
        later.write_text("Changed", encoding="utf-8")
        self.assertEqual(self.cli("stats", "--period", "2024-Q1")["record_count"], 1)
        self.assertIn(rewind.STALE, self.cli("stats", "--period", "2024-Q2", code=1))
        self.cli("exclude", "--file", "Daily_Logs/2024-04-01.md")
        later.unlink()
        self.cli("stats", "--period", "2024-Q1", code=1)

    def test_statistics_discarded_if_policy_changes_during_aggregation(self):
        self.journal()
        self.update()
        self.cli("include", "--topic", "Projects")
        original = rewind.rewind_stats.summarize

        def change(*args, **kwargs):
            result = original(*args, **kwargs)
            self.cli("disable")
            return result

        with patch.object(rewind.rewind_stats, "summarize", side_effect=change):
            self.assertIn("settings changed", self.cli("stats", "--period", "2024", code=1))
        self.assertEqual(self.cli("stats", "--period", "2024")["record_count"], 0)

    def mark_opened(self):
        self.policy.with_name("rewind-opened.json").write_text('{"2024":"2024-12-31"}', encoding="utf-8")

    def test_first_open_december_20_to_31_replay_rechecks_privacy(self):
        period = rewind.rewind_stats.Period.parse("2024")
        path = self.policy.with_name("rewind-opened.json")

        def read(day):
            return rewind.stories(self.vault, self.state, period, today=date.fromisoformat(day))

        for day in ("2023-12-31", "2024-12-19", "2025-01-01", "2025-12-19"):
            with self.assertRaises(rewind.EditionLocked), patch.object(rewind, "_verified_records") as verify:
                read(day)
            verify.assert_not_called()
        self.assertEqual(read("2024-12-31")["stories"], [])
        self.assertFalse(path.exists())
        source = self.journal()
        self.update()
        self.cli("include", "--topic", "Projects")
        source.write_text("Changed", encoding="utf-8")
        with self.assertRaises(rewind.ScopeError):
            read("2025-12-31")
        self.assertFalse(path.exists())
        self.journal()
        self.update()
        self.assertTrue(read("2025-12-31")["stories"])
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"2024": "2025-12-31"})
        self.assertEqual(read("2026-01-01")["record_count"], 1)
        self.cli("exclude", "--topic", "Projects/Alpha")
        self.assertFalse(read("2026-03-01")["stories"])
        self.assertEqual(rewind.edition_state(self.new_workspace("Other") / "scripts", "2024",
                                              today=date(2026, 1, 1))["status"], "locked")
        for invalid in ("bad", "[]", '{"2024":null}', '{"2024":"2024-12-19"}',
                        '{"2024":"2023-12-31"}', '{"2024":"2024-12-31","2024":"2025-12-31"}'):
            path.write_text(invalid, encoding="utf-8")
            with self.assertRaises(rewind.ScopeError):
                read("2026-05-01")

    def test_rewind_cutoff_does_not_shorten_calendar_statistics(self):
        for day in (19, 20, 21, 31):
            self.journal(f"2024-12-{day}.md")
        self.update()
        self.cli("include", "--topic", "Projects")
        period = rewind.rewind_stats.Period.parse("2024")
        for day in range(20, 32):
            state = rewind.edition_state(self.state, "2024", today=date(2024, 12, day))
            self.assertEqual((state["status"], state["days_left"]), ("ready", 0))
        for when in (date(2024, 12, 20), date(2024, 12, 31), date(2025, 1, 1)):
            result = rewind.stories(self.vault, self.state, period, today=when)
            self.assertEqual((result["through"], result["record_count"]), ("2024-12-20", 2))
        self.assertEqual(rewind.statistics(self.vault, self.state, period, today=when)["record_count"], 4)
        self.assertEqual(json.loads(self.policy.with_name("rewind-opened.json").read_text()),
                         {"2024": "2024-12-20"})

    def test_dashboard_scope_preserves_exclusions_and_checks_previous_selection(self):
        self.journal()
        self.update()
        self.cli("include", "--topic", "Projects")
        self.cli("exclude", "--topic", "Projects/Beta")
        self.cli("exclude", "--file", "Daily_Logs/2024-02-29.md")
        before = self.cli("status")
        scope = rewind.dashboard_scope(self.vault, self.state)
        self.assertNotIn("Projects/Beta", scope["choices"])
        for include, previous in [(["Projects/Beta"], scope["include"]), (["Diary"], []),
                                  (["Unknown"], scope["include"]), ("Notes", scope["include"])]:
            with self.assertRaises(ValueError):
                rewind.save_dashboard_scope(self.vault, self.state, include, previous)
        self.assertEqual(before, self.cli("status"))
        result = rewind.save_dashboard_scope(self.vault, self.state, [], scope["include"])
        self.assertFalse(result["enabled"])
        self.assertEqual(dict(before, include=[]), self.cli("status"))

    def test_group_edits_are_visible_only_in_scope_and_preserve_hidden_preferences(self):
        self.journal()
        self.journal("2024-05-01.md", "Beta")
        self.update()
        self.cli("include", "--topic", "Projects")
        clock = date(2024, 12, 31)

        def get():
            data = rewind.dashboard_groups(self.vault, self.state, today=clock)
            data.pop("rows")
            return data

        def save(data):
            rewind.save_dashboard_groups(self.vault, self.state, data, today=clock)

        draft = dict(get(), groups=[dict(id="g1", name="Studio", color=2, shape=3)],
                     rules=[dict(path=["Projects", "Beta"], group="g1")],
                     aliases=[dict(path=["Projects", "Beta"], name="Project B")])
        save(draft)
        before = get()
        self.cli("exclude", "--topic", "Projects/Beta")
        self.assertNotIn("Beta", json.dumps(get()))
        self.assertNotIn("Project B", json.dumps(get()))
        with self.assertRaises(rewind.rewind_groups.Conflict):
            save(before)
        for change in [dict(rules=draft["rules"]), dict(aliases=draft["aliases"]),
                       dict(groups=[dict(draft["groups"][0], shape=True)]),
                       dict(groups=[dict(draft["groups"][0], name="Ungrouped")]),
                       dict(groups=draft["groups"] + [dict(draft["groups"][0], name="Else")]),
                       dict(rules=[dict(path=["Projects", "Alpha"], group="gnone")])]:
            with self.assertRaises(ValueError):
                save(dict(get(), **change))
        save(get())
        self.cli("remove", "--topic", "Projects/Beta")
        self.assertEqual(get()["aliases"], draft["aliases"])
        self.assertEqual(get()["rules"], draft["rules"])
        self.policy.with_name("rewind-groups.json").write_text("{}", encoding="utf-8")
        self.cli("stats", "--period", "2024", code=1)
        with self.assertRaises(rewind.ScopeError):
            get()

    def test_grouped_selection_replay_cutoff_aliases_and_secondary_matches(self):
        self.journal("2024-02-12.md", body="An automatic-tag here.")
        self.journal("2024-03-12.md")
        self.journal("2024-12-20.md", "Beta")
        self.journal("2024-12-31.md", "Alpha Beta")
        self.update()
        self.cli("include", "--topic", "Projects")
        policy = self.policy.read_bytes()
        originals = {p: p.read_bytes() for p in self.daily.glob("*.md")}
        period = rewind.rewind_stats.Period.parse("2024")
        day = date(2024, 12, 31)

        def assign(which):
            draft = rewind.dashboard_groups(self.vault, self.state, today=day)
            draft.pop("rows")
            draft.update(groups=[dict(id="g1", name="Studio", shape=1, color=2),
                                 dict(id="g2", name="Study", shape=2, color=3)],
                         rules=[dict(path=["Projects", "Alpha"], group="g1"),
                                dict(path=["Projects", "Beta"], group=which)],
                         aliases=[dict(path=["Projects", "Alpha"], name="Launch"),
                                  dict(path=["Projects", "Alpha Beta"], name="Late")])
            rewind.save_dashboard_groups(self.vault, self.state, draft, today=day)

        assign("g1")
        grouped = self.cli("stats", "--period", "2024")
        self.assertEqual([t["record_count"] for t in grouped["topics"]], [3, 1])
        top = grouped["topics"][0]
        self.assertEqual(top["representative"], dict(topic="Launch", active_days=2, record_count=2))
        raw = self.cli("stats", "--period", "2024", "--view", "topic")
        self.assertEqual(sum(t["record_count"] for t in raw["topics"]), 5)
        self.assertEqual(sum(t["primary_count"] for t in raw["topics"]), 4)
        movie = rewind.stories(self.vault, self.state, period, today=day, player=True)
        self.assertEqual(movie["record_count"], 3)
        self.assertEqual(movie["leaders"][0]["representative"], top["representative"])
        self.assertEqual(movie["topic_labels"].keys(), {"group:g1"})
        self.assertNotRegex(json.dumps(movie), "Study|Late|Alpha|source_id|Daily_Logs")
        assign("g2")
        replay = rewind.stories(self.vault, self.state, period, today=date(2025, 3, 1), language="en")
        self.assertEqual([t["topic"] for t in replay["leaders"]], ["Studio", "Study"])
        self.assertEqual([t["record_count"] for t in replay["leaders"]], [2, 1])
        self.assertEqual(self.policy.read_bytes(), policy)
        self.assertEqual({p: p.read_bytes() for p in self.daily.glob("*.md")}, originals)

    def test_private_export_inlines_only_the_selected_theme_and_escapes_topics(self):
        assets = ROOT / "scripts" / "classification_review_ui"
        item = dict(kind="streak", evidence={"days": 14}, topics=["</script><script>alert(7)</script>"])
        result = dict(period="2024", stories=[item], topic_count=7, language="en", active_days=14, record_count=15)
        self.assertEqual(rewind_export.theme(result), "pulse")
        html = rewind_export.render(result, assets).decode()
        self.assertEqual(html.count("<script>"), 1)
        self.assertEqual(html.count("</script>"), 1)
        self.assertEqual(html.count("data:audio/mpeg;base64,"), 1)
        self.assertNotIn('src="http', html)
        self.assertIn(r"\u003c/script>", html)
        item["evidence"]["days"] = 3
        self.assertEqual(rewind_export.theme(result), "prism")
        self.assertEqual(rewind_export.theme(dict(result, topic_count=2)), "rewind")

    def test_dashboard_routes_and_opening_boundary(self):
        self.journal()
        self.update()

        class Handler(dashboard.ClassificationReviewHandler):
            vault_dir = str(self.vault)
            metadata_path = str(self.index)
            rules_path = str(self.vault / "Classification_Rules.md")

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.csrf_token = "test-dashboard-token"
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(server.server_close)
        self.addCleanup(worker.join, 3)
        self.addCleanup(server.shutdown)

        def request(path, data=None, status=200, token=True):
            headers = {"Content-Type": "application/json"}
            if token:
                headers["X-Log2Topic-Token"] = server.csrf_token
            conn = HTTPConnection(*server.server_address, timeout=4)
            try:
                body = None if data is None else json.dumps(data)
                conn.request("GET" if data is None else "POST", path, body=body, headers=headers)
                response = conn.getresponse()
                content = response.read()
                self.assertEqual(response.status, status, (path, content[:160]))
                if response.getheader("Content-Type").startswith("application/json"):
                    self.assertEqual(response.getheader("Cache-Control"), "no-store")
                    return json.loads(content)
                return content
            finally:
                conn.close()

        for route in ("/", "/review"):
            self.assertIn(b'id="statsPage"', request(route))
        for asset in ("groups.js", "groups.css", "rewind.css", "letterbox.css", "rewind.js", "stories.js",
                      "stories.css", "rewind.mp3", "logo.ico",
                      "pulse.mp3", "prism.mp3", "topic-map.js", "dashboard-kit.js", "review-markdown.js", "l2t.svg"):
            self.assertTrue(request("/" + asset))
        scope, stats, opening = ("/api/rewind/" + key for key in ("scope", "stats", "open"))
        year = {"year": "2024"}
        with patch.object(dashboard, "date") as clock:
            clock.today.return_value = date(2024, 12, 19)
            self.assertFalse(request(stats)["enabled"])
            self.assertIn("Projects/Alpha", request(scope)["choices"])
            change = dict(previous=[], include=["Projects"])
            request(scope, change, 403, token=False)
            self.assertTrue(request(scope, change)["enabled"])
            request(scope, change, 409)
            for period in ("2024-02", "2024-Q1", "2024"):
                payload = request(stats + "?depth=1&period=" + period)
                self.assertEqual(payload["stats"]["record_count"], 1)
                self.assertEqual(payload["edition"]["days_left"], 1)
                self.assertNotRegex(json.dumps(payload), "Sample text|source_id|stories|Daily_Logs")
            for query in ("?depth=6", "?depth=0", "?period=2024&period=2023", "?today=2024-12-31"):
                request(stats + query, status=400)
            request(opening, status=404)
            request(opening, year, 403, token=False)
            request(opening, dict(year, today="2024-12-31"), 400)
            request(opening, {"year": 2024}, 400)
            request(opening, {"year": "2024-03"}, 400)
            self.assertEqual(request(opening, year, 403)["code"], "locked")
            play = "/api/rewind/play"
            request(play, year, 403, token=False)
            self.assertEqual(request(play, year, 403)["code"], "locked")
            clock.today.return_value = date(2024, 12, 31)
            self.assertEqual(request(stats)["edition"]["status"], "ready")
            export = "/api/rewind/export"
            request(export, year, 403)
            request(opening, dict(year, language="invalid"), 400)
            request(play, dict(year, language="ko", auto_language="yes"), 400)
            self.assertFalse(self.policy.with_name("rewind-opened.json").exists())
            self.assertEqual(request(opening, year)["stories"][0]["kind"], "first_page")
            clock.today.return_value = date(2025, 1, 1)
            self.assertEqual(request(stats)["edition"]["opened_years"], ["2024"])
            self.assertEqual(request(stats + "?period=2024")["edition"]["status"], "opened")
            opened = request(opening, year)
            self.assertTrue(opened["stories"])
            self.assertNotIn("book_pages", opened)
            request(export, year, 403, token=False)
            page = request(export, dict(year, language="ko")).decode()
            self.assertIn('"auto_language":false', page)
            automatic = request(play, dict(year, language="ko", auto_language=True)).decode()
            self.assertIn('"auto_language":true', automatic)
            self.assertEqual(request(play, dict(year, language="ko")).decode(), page)
            self.assertIn('id="ticks"', page)
            self.assertIn('id="shelf"', page)
            self.assertIn('class="pass"', page)
            self.assertIn('playRewind(', page)
            self.assertIn('"book_pages":{', page)
            self.assertIn('lang="ko"', page)
            self.assertIn("data:audio/mpeg;base64,", page)
            self.assertIn("script-src 'sha256-", page)
            self.assertNotRegex(page, "Sample text|source_id|Daily_Logs|/api/|"+server.csrf_token)
            groups = "/api/rewind/groups"
            data = request(groups)
            self.assertEqual(data.pop("rows"), [{"category": ["Projects", "Alpha"], "count": 1}])
            data.update(groups=[dict(id="g1", name="Team", color=6, shape=3),
                                dict(id="g2", name="No records", color=0, shape=0)],
                        rules=[dict(path=["Projects", "Alpha"], group="g1")],
                        aliases=[dict(path=["Projects", "Alpha"], name="Launch")])
            request(groups, data, 403, token=False)
            self.assertTrue(request(groups, data)["saved"])
            self.assertEqual(request(groups, data, 409)["code"], "group_conflict")
            grouped = request(stats + "?period=2024")
            self.assertEqual(grouped["grouping"]["view"], "group")
            self.assertEqual(grouped["stats"]["topics"][0]["topic"], "Team")
            self.assertEqual(request(stats + "?period=2024&view=project&group=")["stats"]["record_count"], 0)
            project = request(stats + "?period=2024&view=project&group=g1")["stats"]["topics"][0]
            self.assertEqual(project["topic"], "Launch")
            path = stats + "?period=2024&view=topic&group=g1&project=" + project["project_id"]
            self.assertEqual(request(path)["stats"]["topics"][0]["topic"], "Projects/Alpha")
            request(stats + "?view=group&group=g1", status=400)
            request(stats + "?view=unknown", status=400)
            movie = request(play, dict(year, language="en")).decode()
            self.assertEqual(movie, request(export, dict(year, language="en")).decode())
            self.assertIn('"grouped":true', movie)
            self.assertIn('"group:g1":{"name":"Team","color":6,"shape":3}', movie)
            self.assertIn('"topic":"Launch"', movie)
            self.assertNotRegex(movie, "No records|Sample text|source_id|Daily_Logs|Projects/Alpha|project_id")
            request(opening, {"year": "2023"}, 403)
            self.policy.with_name("rewind-opened.json").write_text("{}", encoding="utf-8")
            request(opening, year, 403)
            self.policy.with_name("rewind-opened.json").write_text("bad", encoding="utf-8")
            self.assertEqual(request(stats)["edition"]["status"], "unavailable")
            request(opening, year, 409)

    def test_story_public_entrypoint_and_bad_arguments(self):
        def run(*args):
            return subprocess.run([sys.executable, "-B", str(ROOT / "log2topic.py"),
                                   "rewind", "stories", *args], capture_output=True, timeout=20,
                                  encoding="utf-8", env=dict(os.environ, PYTHONIOENCODING="utf-8"))

        locked = run("--period", "9999")
        self.assertEqual(locked.returncode, 1)
        self.assertIn("sealed", locked.stderr)
        self.assertFalse(locked.stdout)
        for args in ([], ["--period", "2024-Q1"], ["--period", "0000"], ["--period", "2024-01"],
                     ["--period", "2024", "--limit", "0"], ["--period", "2024", "--limit", "11"],
                     ["--period", "2024", "--entries"]):
            with self.subTest(args=args), redirect_stderr(StringIO()), self.assertRaises(SystemExit) as exc:
                rewind.main(["stories", *args])
            self.assertEqual(exc.exception.code, 2)
        self.assertFalse(self.state.exists())
        self.journal()
        self.journal("2024-03-01.md")
        self.update()
        self.cli("include", "--topic", "Projects")
        self.mark_opened()
        english = run("--period", "2024", "--language", "en", "--limit", "1")
        self.assertEqual(english.returncode, 0, english.stderr)
        first, = json.loads(english.stdout)["stories"]
        self.assertEqual(first["title"], "The first page")
        with patch.dict(os.environ, LOG2TOPIC_LANGUAGE="ko"):
            first = self.cli("stories", "--period", "2024")["stories"][0]
            self.assertEqual(first["title"], "올해의 첫 페이지")

    def test_stories_apply_privacy_before_current_and_previous_year_selection(self):
        self.journal("2023-01-01.md", "Alpha Beta")
        self.journal("2023-01-02.md", "Beta")
        self.journal("2024-01-01.md", body="Category: Projects/Alpha, Diary/Family\nPrivate")
        self.journal("2024-01-02.md", body="An automatic-tag inside the entry.")
        self.journal("2024-01-03.md", "Alpha Beta")
        self.journal("2024-01-04.md", "Alpha Beta")
        self.journal("2024-01-05.md", body="#### Hidden heading\nHidden text")
        self.journal("2024-01-06.md")
        self.update()
        self.cli("include", "--topic", "Projects")
        self.cli("include", "--topic", "Diary")
        entries = self.cli("preview", "--entries")["entries"]
        self.cli("exclude", "--topic", "Diary")
        self.cli("exclude", "--topic", "Projects/Beta")
        self.cli("exclude", "--file", "Daily_Logs/2024-01-03.md")
        self.cli("exclude", "--id", next(r["source_id"] for r in entries if r["date"] == "2024-01-04"))

        def snapshot():
            return {p: p.read_bytes() for p in self.vault.rglob("*") if p.is_file()}

        self.mark_opened()
        before = snapshot()
        selected = self.cli("stories", "--period", "2024")
        self.assertEqual(selected["record_count"], 2)
        self.assertEqual(selected["active_days"], 2)
        self.assertEqual(selected["topic_count"], 1)
        self.assertEqual(selected["stories"][0]["evidence"]["day"], "2024-01-05")
        self.assertIn("discovery", [s["kind"] for s in selected["stories"]])
        payload = json.dumps(selected)
        self.assertNotRegex(payload, "Private|Diary|Family|Hidden|Beta|Daily_Logs|source_id|2023|automatic-tag")
        for row in entries:
            self.assertNotIn(row["source_id"], payload)
        self.assertEqual(before, snapshot())
        self.cli("exclude", "--file", "Daily_Logs/2023-01-01.md")
        self.assertNotIn("discovery", [s["kind"] for s in self.cli("stories", "--period", "2024")["stories"]])

    def test_stories_recheck_policy_and_verify_prior_but_not_later_journals(self):
        earlier = self.journal("2023-01-01.md")
        current = self.journal()
        later = self.journal("2025-01-01.md")
        self.update()
        self.cli("include", "--topic", "Projects")
        later.write_text("Changed", encoding="utf-8")
        self.mark_opened()
        self.assertEqual(self.cli("stories", "--period", "2024")["record_count"], 1)
        original = rewind.rewind_stories.select

        def change(*args, **kwargs):
            result = original(*args, **kwargs)
            self.cli("disable")
            return result

        with patch.object(rewind.rewind_stories, "select", side_effect=change):
            self.assertIn("settings changed", self.cli("stories", "--period", "2024", code=1))
        self.cli("include", "--topic", "Projects")
        earlier.write_text("Changed", encoding="utf-8")
        self.assertIn(rewind.STALE, self.cli("stories", "--period", "2024", code=1))
        self.cli("exclude", "--file", "Daily_Logs/2023-01-01.md")
        current.unlink()
        self.assertIn(rewind.STALE, self.cli("stories", "--period", "2024", code=1))

    def test_metadata_only_distinct_dated_units_and_no_side_effects(self):
        (self.daily / "hidden.png").write_bytes(b"fixture")
        self.journal("2024-02-29.md", body="#### Hidden heading\nHidden text\n![](hidden.png)")
        self.journal("folder/240228-log.md")
        self.journal("24.02.27.md")
        self.journal("2024-02-30.md")
        self.journal("undated.md")
        self.journal("9999-12-31.md")
        self.journal("2024-03-01.md", "Beta")
        self.update("--no-persist-source-ids")
        self.assertEqual(self.cli("preview"), {"eligible": 0})
        self.cli("include", "--topic", "projects/alpha")
        self.assertFalse(self.cli("include", "--topic", "Projects/Alpha")["changed"])

        def snapshot():
            return {p: p.read_bytes() for p in self.vault.rglob("*") if p.is_file()}

        before = snapshot()
        self.assertEqual(self.cli("preview"), {"eligible": 3})
        data = self.cli("preview", "--entries")
        self.assertEqual([r["date"] for r in data["entries"]],
                         ["2024-02-27", "2024-02-28", "2024-02-29"])
        for r in data["entries"]:
            self.assertEqual(set(r), {"source_id", "date", "topic", "topics"})
            self.assertEqual(r["topic"], "Projects/Alpha")
        self.assertNotRegex(json.dumps(data), "Hidden|hidden|Daily_Logs|folder|Beta")
        self.assertEqual(before, snapshot())
        self.assertEqual(len(rewind.eligible_records(self.vault, self.state, today=date(2024, 2, 27))), 1)

    def test_all_paths_must_be_allowed_and_each_source_counts_once(self):
        self.journal(body="Category: Projects/Alpha, Diary/Family\nPrivate sample")
        self.journal("2024-02-28.md", body="An automatic-tag inside the entry.")
        self.update()
        self.cli("include", "--topic", "Projects/Alpha")
        self.assertEqual(self.cli("preview")["eligible"], 0)
        self.cli("include", "--topic", "Diary")
        self.cli("include", "--topic", "Projects")
        first, second = self.cli("preview", "--entries")["entries"]
        self.assertEqual(first["topics"], ["Projects/Alpha", "Projects/Beta"])
        self.assertEqual(second["topics"], ["Diary/Family", "Projects/Alpha"])
        entry = json.loads(self.index.read_bytes())["entries"][second["source_id"]]
        self.assertEqual(second["topic"], "/".join(entry["primary_category"]))
        self.cli("exclude", "--topic", "Diary/Family")
        self.cli("exclude", "--topic", "Projects/Beta")
        self.assertEqual(self.cli("preview")["eligible"], 0)
        self.cli("remove", "--topic", "Projects/Beta")
        self.assertEqual(self.cli("preview")["eligible"], 1)

    def test_refinement_and_unresolved_entries(self):
        (self.daily / "2024-01-01.md").write_text(
            "# Notes\n## Books\nRead a novel-key.\n## Books\nNeeds a child.\n"
            "# Unknown\n## Unknown\nUnsorted entry.\n", encoding="utf-8")
        self.update()
        self.cli("include", "--topic", "Notes/Books/Fiction")
        entry, = self.cli("preview", "--entries")["entries"]
        self.assertEqual(entry["topic"], "Notes/Books/Fiction")
        self.cli("include", "--topic", "Notes")
        self.assertEqual(self.cli("preview")["eligible"], 1)
        self.cli("exclude", "--topic", "Notes/Books")
        self.assertEqual(self.cli("preview")["eligible"], 0)

    def test_original_heading_cannot_be_hidden_by_manual_assignment(self):
        path = self.journal(body="Category: Diary/Family\nExample")
        self.update()
        self.update()
        self.cli("include", "--topic", "Diary")
        self.assertEqual(self.cli("preview")["eligible"], 0)
        self.cli("exclude", "--topic", "Projects")
        self.assertEqual(self.cli("preview")["eligible"], 0)
        self.assertIn("Category: Diary/Family", path.read_text(encoding="utf-8"))

    def test_exclusions_survive_disable_and_id_follows_a_rename(self):
        path = self.journal()
        self.journal("nested/2024-03-01 record.md", "Alpha Beta")
        self.update()
        self.cli("include", "--topic", "Projects")
        self.cli("exclude", "--topic", "Projects/Alpha")
        self.assertEqual(self.cli("preview")["eligible"], 1)
        self.cli("remove", "--topic", "Projects/Alpha")
        sid = self.cli("preview", "--entries")["entries"][0]["source_id"]
        rel = "Daily_Logs/nested/2024-03-01 record.md"
        self.cli("exclude", "--id", sid.upper())
        self.cli("exclude", "--file", rel)
        path.rename(self.daily / "2024-04-01.md")
        self.update()
        self.assertEqual(self.cli("preview")["eligible"], 0)
        self.assertEqual(self.cli("disable"), {"changed": True, "enabled": False})
        self.assertEqual(self.cli("status")["include"], [])
        self.assertFalse(self.cli("disable")["changed"])
        self.assertEqual(self.cli("status")["ids"], [sid])
        self.cli("include", "--topic", "Projects")
        self.assertEqual(self.cli("preview")["eligible"], 0)
        self.cli("remove", "--file", rel)
        self.assertEqual(self.cli("preview")["eligible"], 1)
        self.cli("remove", "--id", sid)
        self.assertEqual(self.cli("preview")["eligible"], 2)

    def test_blocked_category_renames_require_review(self):
        self.journal()
        self.update()
        self.cli("include", "--topic", "Projects")
        self.cli("exclude", "--topic", "Projects/Alpha")
        rules = self.vault / "Classification_Rules.md"
        rules.write_text(RULES.replace("Alpha", "ALPHA"), encoding="utf-8")
        self.update()
        self.assertEqual(self.cli("preview")["eligible"], 0)
        rules.write_text(RULES.replace("Alpha", "New"), encoding="utf-8")
        self.journal(topic="New")
        self.update()
        self.cli("preview", code=1)
        self.cli("exclude", "--topic", "Projects/New")
        self.cli("remove", "--topic", "projects/alpha")
        self.assertEqual(self.cli("preview")["eligible"], 0)

    def test_moved_file_and_lost_ids_cannot_silently_reappear(self):
        path = self.journal()
        self.update()
        self.cli("include", "--topic", "Projects")
        sid = self.cli("preview", "--entries")["entries"][0]["source_id"]
        self.cli("exclude", "--file", "Daily_Logs/" + path.name)
        path.rename(self.daily / "2024-03-12.md")
        self.update()
        self.cli("preview", code=1)
        self.cli("exclude", "--id", sid)
        self.cli("remove", "--file", "Daily_Logs/" + path.name)
        self.assertEqual(self.cli("preview")["eligible"], 0)
        self.journal("2024-03-12.md", body="<!-- research-notes-source-id: 11aa22bb -->\nChanged.")
        self.update()
        self.cli("preview", code=1)
        self.cli("remove", "--id", sid)
        self.assertEqual(self.cli("preview")["eligible"], 1)

    def test_concurrent_exclusion_discards_the_result(self):
        self.journal()
        self.update()
        self.cli("include", "--topic", "Projects")
        original = rewind._check_file

        def change(*args):
            rows = original(*args)
            self.cli("exclude", "--topic", "Projects/Alpha")
            return rows

        with patch.object(rewind, "_check_file", side_effect=change):
            self.cli("preview", "--entries", code=1)
        self.assertEqual(self.cli("preview")["eligible"], 0)

    def test_no_cross_workspace_settings_or_lock_command_arguments(self):
        self.cli("include", "--topic", "Diary")
        self.assertTrue(self.policy.is_file())
        self.assertNotIn("Diary", Path(rewind.get_vault_lock_path(self.vault)).read_text(encoding="utf-8"))
        with patch.dict(os.environ, LOG2TOPIC_WORKSPACE=str(self.new_workspace("Other"))):
            self.assertEqual(self.cli("status")["include"], [])
            self.cli("include", "--topic", "Projects")
        self.assertEqual(self.cli("status")["include"], ["Diary"])
        with VaultProcessLock(self.vault, "test"):
            self.cli("disable", code=3)
        self.assertEqual(self.cli("status")["include"], ["Diary"])

    def test_changed_missing_and_redirected_sources_fail_closed(self):
        path = self.journal()
        self.update()
        self.cli("include", "--topic", "Projects")
        original = path.read_bytes()
        path.write_text("Hidden journal", encoding="utf-8")
        self.cli("preview", "--entries", code=1)
        path.unlink()
        self.cli("preview", code=1)
        path.write_bytes(original)
        real_resolve = Path.resolve

        def redirect(target, *args, **kwargs):
            if target == path:
                return self.base / "external.md"
            return real_resolve(target, *args, **kwargs)

        with patch.object(Path, "resolve", redirect):
            self.cli("preview", code=1)

    def test_policy_corruption_and_bad_targets_never_expand_scope(self):
        self.cli("include", "--topic", "Projects")
        before = self.policy.read_bytes()
        for flag, bad in [("--topic", "Unknown"), ("--topic", "Projects//Alpha"),
                          ("--file", "Daily_Logs/../hidden.md"), ("--file", "/outside.md"),
                          ("--file", "Daily_Logs/missing.md"), ("--id", "deadbeef")]:
            self.cli("exclude", flag, bad, code=1)
            self.assertEqual(before, self.policy.read_bytes())
        for damaged in ['{', '{"version":1}', '{"include":[],"include":["Projects"]}',
                        before.decode().replace('"ids": []', '"ids": ["not-an-id"]')]:
            self.policy.write_text(damaged, encoding="utf-8")
            self.cli("preview", code=1)
            self.cli("include", "--topic", "Diary", code=1)
            self.assertEqual(self.policy.read_text(encoding="utf-8"), damaged)

    def test_invalid_index_cannot_yield_partial_results(self):
        self.cli("include", "--topic", "Projects")
        self.cli("preview", code=1)
        self.journal()
        self.update()
        data = json.loads(self.index.read_bytes())
        original = self.index.read_text(encoding="utf-8")
        sid = next(iter(data["entries"]))
        for change in ({"source_path": "Daily_Logs/../secret.md"}, {"matched_categories": None},
                       {"matched_categories": []},
                       {"source_fingerprint": "corrupt"}, {"source_anchor": "unknown"}):
            payload = json.loads(original)
            payload["entries"][sid].update(change)
            self.index.write_text(json.dumps(payload), encoding="utf-8")
            self.cli("preview", "--entries", code=1)
