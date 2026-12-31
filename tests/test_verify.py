"""Unit tests for optional probe schema and `belisarius verify`."""

import copy
import json
import sys
import unittest

from test_belisarius import ROOT, Sandbox, run
from belisarius import validator


def _probe(**over):
    p = {"cmd": [sys.executable, "-c", "print('probe-ok')"], "expect": "probe-ok"}
    p.update(over)
    return {k: v for k, v in p.items() if v is not None}


class TestProbeSchema(unittest.TestCase):
    def setUp(self):
        self.base = json.loads((ROOT / "data" / "entries" / "optimization" / "pymoo.json").read_text())

    def test_probe_optional_and_existing_entries_valid(self):
        schema = json.loads((ROOT / "schema" / "entry.schema.json").read_text())
        self.assertIn("probe", schema["properties"])
        self.assertNotIn("probe", schema["required"])
        self.assertIn("probe", validator.OPTIONAL)
        loaded, errs = validator.load_entries(ROOT / "data" / "entries")
        self.assertEqual(errs, [])
        probed = 0
        for path, e in loaded:
            self.assertEqual(validator.validate_entry(e, str(path)), [], path)
            if "probe" in e:
                probed += 1
        self.assertGreater(probed, 0)

    def test_valid_probe_accepted(self):
        e = copy.deepcopy(self.base)
        e["probe"] = _probe(input="", timeout_s=10)
        self.assertEqual(validator.validate_entry(e), [])

    def test_invalid_probe_rejected(self):
        cases = [
            "echo hi",
            {},
            {"cmd": []},
            {"cmd": "python3 -c pass"},
            {"cmd": [sys.executable], "timeout_s": 61},
            {"cmd": [sys.executable], "timeout_s": 0},
            {"cmd": [sys.executable], "shell": True},
            {"cmd": [sys.executable], "expect": 1},
        ]
        for probe in cases:
            with self.subTest(probe=probe):
                e = copy.deepcopy(self.base)
                e["probe"] = probe
                self.assertTrue(validator.validate_entry(e))


class TestVerifyCli(Sandbox):
    def _write_probe(self, eid, probe, status="candidate"):
        path = self.entry_path(eid)
        e = json.loads(path.read_text())
        e["probe"] = probe
        e["status"] = status
        path.write_text(json.dumps(e, indent=2) + "\n")
        return path

    def test_passing_probe_dry_run(self):
        path = self._write_probe("pymoo", _probe())
        before = path.read_text()
        r = run("verify", "pymoo", "--json", data_dir=self.data)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        out = json.loads(r.stdout)
        self.assertTrue(out["passed"])
        self.assertEqual(out["reason"], "probe_ok")
        self.assertEqual(out["suggested_status"], "verified")
        self.assertFalse(out["applied"])
        self.assertEqual(path.read_text(), before)

    def test_failing_probe_suggests_rejected(self):
        self._write_probe("pymoo", _probe(cmd=[sys.executable, "-c", "raise SystemExit(2)"]))
        r = run("verify", "pymoo", "--json", data_dir=self.data)
        self.assertNotEqual(r.returncode, 0)
        out = json.loads(r.stdout)
        self.assertFalse(out["passed"])
        self.assertEqual(out["reason"], "probe_exit_2")
        self.assertEqual(out["suggested_status"], "rejected")

    def test_expect_mismatch_and_timeout(self):
        self._write_probe("pymoo", _probe(expect="missing-token"))
        r = run("verify", "pymoo", "--json", data_dir=self.data)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(json.loads(r.stdout)["reason"], "probe_expect_mismatch")

        self._write_probe(
            "pymoo",
            {"cmd": [sys.executable, "-c", "import time; time.sleep(5)"], "timeout_s": 0.2},
        )
        r = run("verify", "pymoo", "--json", data_dir=self.data)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(json.loads(r.stdout)["reason"], "probe_timeout")

    def test_apply_writes_status_only_when_requested(self):
        path = self._write_probe("pymoo", _probe())
        r = run("verify", "pymoo", "--json", data_dir=self.data)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(json.loads(path.read_text())["status"], "candidate")

        r = run("verify", "pymoo", "--apply", "--json", data_dir=self.data)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        out = json.loads(r.stdout)
        self.assertTrue(out["applied"])
        self.assertEqual(json.loads(path.read_text())["status"], "verified")

    def test_non_candidate_uses_status_transition(self):
        self._write_probe("pymoo", {"cmd": [sys.executable, "-c", "raise SystemExit(1)"]}, status="verified")
        r = run("verify", "pymoo", "--json", data_dir=self.data)
        self.assertNotEqual(r.returncode, 0)
        suggested = json.loads(r.stdout)["suggested_status"]
        self.assertEqual(suggested["to"], "degraded")
        self.assertEqual(suggested["reason"], "first_automated_failure")

    def test_probe_input_stdin(self):
        self._write_probe(
            "pymoo",
            {
                "cmd": [sys.executable, "-c", "import sys; sys.stdout.write(sys.stdin.read())"],
                "input": "ping",
                "expect": "ping",
            },
        )
        r = run("verify", "pymoo", "--json", data_dir=self.data)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(json.loads(r.stdout)["passed"])


if __name__ == "__main__":
    unittest.main()
