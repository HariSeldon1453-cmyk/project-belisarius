"""Tests for QUICKSTART/SVG contract (A), search/render (B), and lifecycle CLI (E)."""

import json
import sys
import unittest
from pathlib import Path

from test_belisarius import ROOT, Sandbox, run
from belisarius.search import SearchEngine
from belisarius.storage import fts_query, normalize_search_text
from belisarius.lifecycle import next_status


PROPS = [
    "ct", "!ct", "ct_partial", "det", "rand", "exact", "approx", "no_alloc",
    "in_place", "simd", "parallel", "no_std", "cli", "lib", "vectors",
]
IFACES = ["c_abi", "cpp_lib", "rust_crate", "python_pkg", "cli_pipe", "smtlib2", "json_vectors"]


class TestQuickstartAndSvg(unittest.TestCase):
    def test_quickstart_contract_glossary_and_stage2(self):
        text = (ROOT / "QUICKSTART.md").read_text(encoding="utf-8")
        self.assertIn("Writes must be strict entry JSON", text)
        self.assertIn("reads may use compact CLI output or mixed English/JSON", text)
        self.assertNotIn("status := unset", text)
        self.assertNotIn("SieveIR", text)
        self.assertNotIn("HGP", text)
        self.assertNotIn("PDA", text)
        self.assertIn("Freestanding / no standard library", text)
        for tok in PROPS + IFACES:
            self.assertIn(f"`{tok}`", text)
        highs = (ROOT / "data" / "entries" / "optimization" / "highs.json").read_text(encoding="utf-8")
        entry = json.loads(highs)
        rendered = SearchEngine.compact_full(entry)
        self.assertIn(rendered, text)

    def test_svg_matches_highs_and_drops_false_codec_claim(self):
        svg = (ROOT / "assets" / "notation-map.svg").read_text(encoding="utf-8")
        entry = json.loads((ROOT / "data" / "entries" / "optimization" / "highs.json").read_text())
        for iface in entry["iface"]:
            self.assertIn(iface, svg)
        for prop in entry["spec"]["props"]:
            self.assertIn(prop, svg)
        self.assertIn("license := MIT", svg)
        self.assertIn("probe := none", svg)
        self.assertNotIn("Lossless", svg)
        self.assertNotIn("Reversible", svg)
        self.assertNotIn("unittest", svg)
        self.assertNotIn("props: det, MIT", svg)


class TestSearchRender(Sandbox):
    def test_compact_uses_tab_delimiter(self):
        r = run("list", "--domain", "optimization", data_dir=self.data)
        self.assertEqual(r.returncode, 0, r.stderr)
        line = next(x for x in r.stdout.splitlines() if x.startswith("highs\t"))
        cols = line.split("\t")
        self.assertEqual(cols[0], "highs")
        self.assertTrue(cols[4].startswith("iface:"))
        self.assertNotIn(" | ", line)

    def test_normalize_maps_notation_tokens(self):
        self.assertEqual(normalize_search_text("!ct"), "not_ct")
        self.assertEqual(normalize_search_text("ct"), "ct")
        self.assertIn("c_transpose", normalize_search_text("c^T").split())
        self.assertIn("maps_to", normalize_search_text("->").split())
        self.assertIn("assigned_from", normalize_search_text("<-").split())
        self.assertIn("Highs_run", normalize_search_text("Highs::run").split())
        self.assertIn("Highs", normalize_search_text("Highs::run").split())
        self.assertIn("run", normalize_search_text("Highs::run").split())
        self.assertEqual(fts_query("->"), '"maps_to"')

    def test_search_distinguishes_ct_and_not_ct(self):
        not_ct = {e["id"] for e in json.loads(run("search", "!ct", "--json", data_dir=self.data).stdout)}
        is_ct = {e["id"] for e in json.loads(run("search", "ct", "--json", data_dir=self.data).stdout)}
        self.assertEqual(not_ct, {"flint", "fplll", "ntl"})
        self.assertEqual(is_ct, {"mldsa-native"})

    def test_search_maps_to_and_transpose(self):
        mapped = json.loads(run("search", "--json", "--", "->", data_dir=self.data).stdout)
        self.assertTrue(mapped)
        self.assertLess(len(mapped), 41)
        transposed = {e["id"] for e in json.loads(run("search", "c^T", "--json", data_dir=self.data).stdout)}
        self.assertEqual(transposed, {"highs"})

    def test_empty_notation_query_returns_no_matches(self):
        r = run("search", "???", "--json", data_dir=self.data)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout), [])

    def test_get_text_includes_probe(self):
        path = self.entry_path("pymoo")
        entry = json.loads(path.read_text())
        entry["probe"] = {"cmd": [sys.executable, "-c", "print('ok')"], "expect": "ok"}
        path.write_text(json.dumps(entry, indent=2) + "\n")
        self.assertEqual(run("build", data_dir=self.data).returncode, 0)
        r = run("get", "pymoo", data_dir=self.data)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("probe:", r.stdout)
        self.assertIn("print('ok')", r.stdout)


class TestLifecycleCli(Sandbox):
    def new_entry(self, **over):
        e = json.loads(self.entry_path("flint").read_text())
        e["id"] = "gmp-abe"
        e.update(over)
        p = self.tmp / "new.json"
        p.write_text(json.dumps(e))
        return p

    def test_add_forces_candidate(self):
        p = self.new_entry(status="verified")
        r = run("add", str(p), data_dir=self.data)
        self.assertEqual(r.returncode, 0, r.stderr)
        added = json.loads((self.data / "entries" / "mathematics" / "gmp-abe.json").read_text())
        self.assertEqual(added["status"], "candidate")

    def test_verify_candidate_without_probe_needs_direct_read(self):
        path = self.entry_path("pymoo")
        entry = json.loads(path.read_text())
        entry["status"] = "candidate"
        entry.pop("probe", None)
        path.write_text(json.dumps(entry, indent=2) + "\n")
        r = run("verify", "pymoo", "--json", data_dir=self.data)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        out = json.loads(r.stdout)
        self.assertTrue(out["passed"])
        self.assertEqual(out["suggested_status"], "candidate")
        r = run("verify", "pymoo", "--direct-read", "--json", data_dir=self.data)
        self.assertEqual(json.loads(r.stdout)["suggested_status"], "verified")

    def test_verify_apply_rebuilds_index(self):
        path = self.entry_path("pymoo")
        entry = json.loads(path.read_text())
        entry["status"] = "candidate"
        entry["probe"] = {"cmd": [sys.executable, "-c", "print('ok')"], "expect": "ok"}
        path.write_text(json.dumps(entry, indent=2) + "\n")
        r = run("verify", "pymoo", "--apply", "--json", data_dir=self.data)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(json.loads(path.read_text())["status"], "verified")
        chk = run("check", data_dir=self.data)
        self.assertEqual(chk.returncode, 0, chk.stdout + chk.stderr)

    def test_verify_and_status_transition_agree_on_candidate_fail(self):
        path = self.entry_path("pymoo")
        entry = json.loads(path.read_text())
        entry["status"] = "candidate"
        entry["probe"] = {"cmd": [sys.executable, "-c", "raise SystemExit(2)"]}
        path.write_text(json.dumps(entry, indent=2) + "\n")
        verify = json.loads(run("verify", "pymoo", "--json", data_dir=self.data).stdout)
        trans = json.loads(run("status-transition", "--status", "candidate", "--check", "fail", "--json", data_dir=self.data).stdout)
        self.assertEqual(verify["suggested_status"], "rejected")
        self.assertEqual(trans["to"], "rejected")
        self.assertEqual(next_status("candidate", "fail")["to"], "rejected")


if __name__ == "__main__":
    unittest.main()
