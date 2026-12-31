"""Six model-slot failure-pattern forms: compile, round-trip, append loop."""

import json
import sqlite3
import unittest

from test_belisarius import ROOT, Sandbox, run

SLOTS = ("grok", "claude", "gpt", "gemini", "deepseek", "other")


class TestFailurePatternsRepo(unittest.TestCase):
    def test_six_forms_compile_and_grok_matches_verbatim(self):
        verbatim = (ROOT / "data" / "verbatim" / "a2a-retro-001.txt").read_text(encoding="utf-8")
        for slot in SLOTS:
            path = ROOT / "data" / "failure_patterns" / f"{slot}.json"
            self.assertTrue(path.is_file(), slot)
            doc = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(doc["model_slot"], slot)
            if slot == "grok":
                self.assertEqual(doc["status"], "populated")
                self.assertEqual(doc["body"], verbatim)
            else:
                self.assertEqual(doc["status"], "empty_ready")
                self.assertEqual(doc["body"], "")
        self.assertEqual(run("build").returncode, 0)
        con = sqlite3.connect(f"file:{(ROOT / 'data' / 'db' / 'belisarius.sqlite').as_posix()}?mode=ro", uri=True)
        try:
            rows = {r[0]: r for r in con.execute("SELECT model_slot, status, body FROM failure_patterns")}
        finally:
            con.close()
        self.assertEqual(set(rows), set(SLOTS))
        self.assertEqual(rows["grok"][2], verbatim)
        got = run("failure-get", "grok", "--json")
        self.assertEqual(got.returncode, 0, got.stderr)
        self.assertEqual(json.loads(got.stdout)["body"], verbatim)
        self.assertEqual(run("check").returncode, 0)
        self.assertEqual(len(list((ROOT / "data" / "entries").rglob("*.json"))), 42)


class TestFailurePatternLoop(Sandbox):
    def setUp(self):
        super().setUp()
        src = ROOT / "data" / "failure_patterns"
        dest = self.data / "failure_patterns"
        dest.mkdir()
        for slot in SLOTS:
            dest.joinpath(f"{slot}.json").write_text(src.joinpath(f"{slot}.json").read_text(encoding="utf-8"), encoding="utf-8")
        self.assertEqual(run("build", data_dir=self.data).returncode, 0)

    def test_append_rebuild_round_trip(self):
        before = json.loads(run("failure-get", "claude", "--json", data_dir=self.data).stdout)
        self.assertEqual(before["status"], "empty_ready")
        marker = "A12: compact_full += probe ;; dict encoding UNSPEC"
        app = run("failure-append", "claude", "--actor", "claude", "--text", marker, data_dir=self.data)
        self.assertEqual(app.returncode, 0, app.stdout + app.stderr)
        after = json.loads(run("failure-get", "claude", "--json", data_dir=self.data).stdout)
        self.assertEqual(after["status"], "populated")
        self.assertIn(marker, after["body"])
        disk = json.loads((self.data / "failure_patterns" / "claude.json").read_text(encoding="utf-8"))
        self.assertEqual(disk["body"], after["body"])
        self.assertEqual(run("check", data_dir=self.data).returncode, 0)
        grok = json.loads((self.data / "failure_patterns" / "grok.json").read_text(encoding="utf-8"))
        self.assertEqual(grok["body"], (ROOT / "data" / "verbatim" / "a2a-retro-001.txt").read_text(encoding="utf-8"))

    def test_cross_slot_read_ok(self):
        one = run("failure-get", "grok", "--json", data_dir=self.data)
        self.assertEqual(one.returncode, 0, one.stderr)
        self.assertEqual(json.loads(one.stdout)["model_slot"], "grok")
        all_slots = run("failure-get", "--all", "--json", data_dir=self.data)
        self.assertEqual(all_slots.returncode, 0, all_slots.stderr)
        self.assertEqual({row["model_slot"] for row in json.loads(all_slots.stdout)}, set(SLOTS))

    def test_cross_slot_write_rejected(self):
        before = (self.data / "failure_patterns" / "gpt.json").read_text(encoding="utf-8")
        bad = run("failure-append", "gpt", "--actor", "claude", "--text", "cross-write", data_dir=self.data)
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("cross-model write forbidden", bad.stderr)
        self.assertEqual((self.data / "failure_patterns" / "gpt.json").read_text(encoding="utf-8"), before)
        missing = run("failure-append", "gpt", "--text", "no-actor", data_dir=self.data)
        self.assertNotEqual(missing.returncode, 0)
        env_bad = run(
            "failure-append", "gpt", "--text", "env-cross",
            data_dir=self.data, env_extra={"BELISARIUS_ACTOR_SLOT": "gemini"},
        )
        self.assertNotEqual(env_bad.returncode, 0)
        self.assertIn("cross-model write forbidden", env_bad.stderr)

    def test_same_slot_write_ok(self):
        app = run("failure-append", "other", "--actor", "other", "--text", "same-slot-ok", data_dir=self.data)
        self.assertEqual(app.returncode, 0, app.stdout + app.stderr)
        env_ok = run(
            "failure-append", "deepseek", "--text", "env-same-slot",
            data_dir=self.data, env_extra={"BELISARIUS_ACTOR_SLOT": "deepseek"},
        )
        self.assertEqual(env_ok.returncode, 0, env_ok.stdout + env_ok.stderr)
        got = json.loads(run("failure-get", "deepseek", "--json", data_dir=self.data).stdout)
        self.assertIn("env-same-slot", got["body"])
        self.assertEqual(run("check", data_dir=self.data).returncode, 0)


if __name__ == "__main__":
    unittest.main()
