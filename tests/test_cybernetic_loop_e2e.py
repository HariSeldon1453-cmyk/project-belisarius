"""End-to-end cybernetic loop: candidate -> verify -> runtime feedback -> recovery."""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from test_belisarius import ROOT, run


def _probe(ok: bool) -> dict:
    if ok:
        return {"cmd": [sys.executable, "-c", "print('loop-ok')"], "expect": "loop-ok"}
    return {"cmd": [sys.executable, "-c", "raise SystemExit(1)"]}


class TestCyberneticLoopE2E(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="belisarius-loop-"))
        self.data = self.tmp / "data"
        (self.data / "entries").mkdir(parents=True)
        r = run("build", data_dir=self.data)
        self.assertEqual(r.returncode, 0, r.stderr)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _template(self) -> dict:
        return json.loads((ROOT / "data" / "entries" / "optimization" / "pymoo.json").read_text())

    def _stage(self, eid: str, probe: dict) -> Path:
        e = self._template()
        e["id"] = eid
        e["status"] = "candidate"
        e["probe"] = probe
        src = self.tmp / f"{eid}.json"
        src.write_text(json.dumps(e, indent=2) + "\n")
        r = run("add", str(src), data_dir=self.data)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        path = self.data / "entries" / e["domain"] / f"{eid}.json"
        self.assertEqual(json.loads(path.read_text())["status"], "candidate")
        return path

    def _status(self, path: Path) -> str:
        return json.loads(path.read_text())["status"]

    def _write_status(self, path: Path, status: str) -> None:
        e = json.loads(path.read_text())
        e["status"] = status
        path.write_text(json.dumps(e, indent=2, ensure_ascii=True) + "\n")
        r = run("build", data_dir=self.data)
        self.assertEqual(r.returncode, 0, r.stderr)

    def _transition(self, eid: str, check: str, consecutive=None) -> dict:
        args = ["status-transition", "--id", eid, "--check", check, "--json"]
        if consecutive is not None:
            args += ["--consecutive-failures", str(consecutive)]
        r = run(*args, data_dir=self.data)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return json.loads(r.stdout)

    def test_passing_candidate_becomes_verified(self):
        path = self._stage("loop-pass", _probe(True))
        dry = run("verify", "loop-pass", "--json", data_dir=self.data)
        self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
        out = json.loads(dry.stdout)
        self.assertTrue(out["passed"])
        self.assertFalse(out["applied"])
        self.assertEqual(self._status(path), "candidate")

        applied = run("verify", "loop-pass", "--apply", "--json", data_dir=self.data)
        self.assertEqual(applied.returncode, 0, applied.stdout + applied.stderr)
        self.assertTrue(json.loads(applied.stdout)["applied"])
        self.assertEqual(self._status(path), "verified")

    def test_failing_candidate_becomes_rejected(self):
        path = self._stage("loop-fail", _probe(False))
        dry = run("verify", "loop-fail", "--json", data_dir=self.data)
        self.assertNotEqual(dry.returncode, 0)
        self.assertEqual(json.loads(dry.stdout)["suggested_status"], "rejected")
        self.assertEqual(self._status(path), "candidate")

        applied = run("verify", "loop-fail", "--apply", "--json", data_dir=self.data)
        self.assertNotEqual(applied.returncode, 0)
        self.assertTrue(json.loads(applied.stdout)["applied"])
        self.assertEqual(self._status(path), "rejected")

    def test_runtime_fail_degrade_quarantine_and_recover(self):
        path = self._stage("loop-runtime", _probe(True))
        applied = run("verify", "loop-runtime", "--apply", "--json", data_dir=self.data)
        self.assertEqual(applied.returncode, 0, applied.stdout + applied.stderr)
        self.assertEqual(self._status(path), "verified")
        r = run("build", data_dir=self.data)
        self.assertEqual(r.returncode, 0, r.stderr)

        first = self._transition("loop-runtime", "fail")
        self.assertEqual((first["from"], first["to"]), ("verified", "degraded"))
        self._write_status(path, first["to"])

        second = self._transition("loop-runtime", "fail", consecutive=2)
        self.assertEqual((second["from"], second["to"]), ("degraded", "quarantined"))
        self._write_status(path, second["to"])

        recovered = self._transition("loop-runtime", "pass")
        self.assertEqual((recovered["from"], recovered["to"]), ("quarantined", "verified"))
        self._write_status(path, recovered["to"])
        self.assertEqual(self._status(path), "verified")
        self.assertEqual(run("check", data_dir=self.data).returncode, 0)


if __name__ == "__main__":
    unittest.main()
