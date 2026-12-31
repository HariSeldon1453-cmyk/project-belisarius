import json
import sqlite3
import unittest

from test_belisarius import ROOT, Sandbox, run
from belisarius import validator
from belisarius.lifecycle import next_status, LifecycleError
from belisarius.storage import DICTIONARY_STATUSES


class TestDictionaryLifecycle(Sandbox):
    def test_status_enum_extended(self):
        self.assertEqual(
            validator.STATUSES,
            ["candidate", "verified", "degraded", "quarantined", "rejected"],
        )
        self.assertEqual(tuple(validator.STATUSES), DICTIONARY_STATUSES)
        schema = json.loads((ROOT / "schema" / "entry.schema.json").read_text())
        self.assertEqual(schema["properties"]["status"]["enum"], validator.STATUSES)
        self.assertIn("Archimedes", schema["properties"]["status"]["description"])
        ddl = (ROOT / "schema" / "belisarius.sql").read_text()
        self.assertIn("degraded", ddl)
        self.assertIn("quarantined", ddl)
        self.assertIn("dictionary API-drift status", ddl)

    def test_new_statuses_validate_and_store(self):
        base = json.loads(self.entry_path("pymoo").read_text())
        for status in ("degraded", "quarantined"):
            e = dict(base, status=status)
            self.assertEqual(validator.validate_entry(e), [])
        con = sqlite3.connect(self.data / "db" / "belisarius.sqlite")
        try:
            for status in validator.STATUSES:
                con.execute("UPDATE entries SET status=? WHERE id='pymoo'", (status,))
            with self.assertRaises(sqlite3.IntegrityError):
                con.execute("UPDATE entries SET status='assembled' WHERE id='pymoo'")
        finally:
            con.close()

    def test_existing_entries_unchanged(self):
        entries = []
        for path in sorted((self.data / "entries").rglob("*.json")):
            entries.append(json.loads(path.read_text()))
        self.assertEqual(len(entries), 45)
        self.assertTrue(all(e.get("status") in validator.STATUSES for e in entries))
        self.assertTrue(any(e.get("status") == "verified" for e in entries))
        self.assertFalse(any(e.get("status") is None for e in entries))

    def test_transition_rules(self):
        self.assertEqual(next_status("candidate", "pass", direct_read=True)["to"], "verified")
        self.assertEqual(next_status("candidate", "pass", direct_read=False)["to"], "candidate")
        self.assertEqual(next_status("candidate", "fail")["to"], "rejected")
        self.assertEqual(next_status("verified", "fail")["to"], "degraded")
        self.assertEqual(next_status("degraded", "fail", consecutive_failures=1)["to"], "degraded")
        self.assertEqual(next_status("degraded", "fail", consecutive_failures=2)["to"], "quarantined")
        self.assertEqual(next_status("degraded", "fail")["to"], "quarantined")
        self.assertEqual(next_status("degraded", "pass")["to"], "verified")
        self.assertEqual(next_status("quarantined", "pass")["to"], "verified")
        self.assertEqual(next_status("rejected", "pass", direct_read=True)["to"], "rejected")
        self.assertEqual(next_status("rejected", "fail")["to"], "rejected")
        overridden = next_status("rejected", "pass", human_override=True, human_status="verified")
        self.assertEqual(overridden["to"], "verified")
        self.assertEqual(overridden["reason"], "human_override")
        with self.assertRaises(LifecycleError):
            next_status("verified", "maybe")

    def test_cli_status_transition_does_not_rewrite(self):
        before = self.entry_path("py-tree-sitter").read_text()
        r = run("status-transition", "--id", "py-tree-sitter", "--check", "pass", "--direct-read", "--json", data_dir=self.data)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual(out["from"], "verified")
        self.assertEqual(out["to"], "verified")
        self.assertEqual(self.entry_path("py-tree-sitter").read_text(), before)

        r = run("audit-status", "--status", "verified", "--check", "fail", "--json", data_dir=self.data)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(json.loads(r.stdout)["to"], "degraded")

        r = run("status-transition", "--status", "rejected", "--check", "fail", "--json", data_dir=self.data)
        self.assertEqual(json.loads(r.stdout)["to"], "rejected")


if __name__ == "__main__":
    unittest.main()
