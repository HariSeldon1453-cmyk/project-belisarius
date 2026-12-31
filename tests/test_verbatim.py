"""Round-trip verbatim sidecar records through build, SQLite, and check."""

import hashlib
import json
import sqlite3
import unittest

from test_belisarius import ROOT, Sandbox, run


class TestVerbatimRoundTrip(unittest.TestCase):
    def test_repo_verbatim_matches_sqlite(self):
        src = ROOT / "data" / "verbatim" / "a2a-retro-001.txt"
        self.assertTrue(src.is_file())
        raw = src.read_bytes()
        body = raw.decode("utf-8")
        digest = hashlib.sha256(raw).hexdigest()
        self.assertIn("OBS_MAGIC:", body)
        self.assertIn("OBS_GROK:", body)
        self.assertIn("A2A_V1_1:", body)
        r = run("build")
        self.assertEqual(r.returncode, 0, r.stderr)
        con = sqlite3.connect(f"file:{(ROOT / 'data' / 'db' / 'belisarius.sqlite').as_posix()}?mode=ro", uri=True)
        try:
            row = con.execute(
                "SELECT id, source_path, body, sha256 FROM verbatim_records WHERE id=?",
                ("a2a-retro-001",),
            ).fetchone()
        finally:
            con.close()
        self.assertIsNotNone(row)
        self.assertEqual(row[1], "verbatim/a2a-retro-001.txt")
        self.assertEqual(row[2], body)
        self.assertEqual(row[3], digest)
        sql = run("sql", "SELECT body FROM verbatim_records WHERE id='a2a-retro-001'", "--json")
        self.assertEqual(sql.returncode, 0, sql.stderr)
        self.assertEqual(json.loads(sql.stdout)[0]["body"], body)
        chk = run("check")
        self.assertEqual(chk.returncode, 0, chk.stdout + chk.stderr)
        self.assertEqual(len(list((ROOT / "data" / "entries").rglob("*.json"))), 42)


class TestVerbatimSandbox(Sandbox):
    def test_sandbox_without_verbatim_still_builds(self):
        con = sqlite3.connect(self.data / "db" / "belisarius.sqlite")
        try:
            n = con.execute("SELECT count(*) FROM verbatim_records").fetchone()[0]
        finally:
            con.close()
        self.assertEqual(n, 0)
        self.assertEqual(run("check", data_dir=self.data).returncode, 0)


if __name__ == "__main__":
    unittest.main()
