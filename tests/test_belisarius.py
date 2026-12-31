"""Unit + end-to-end tests for the belisarius dictionary CLI."""

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BIN = ROOT / "bin" / "belisarius"
sys.path.insert(0, str(ROOT))

from belisarius import validator  # noqa: E402


def run(*args, data_dir=None, env_extra=None):
    env = dict(os.environ)
    env.pop("BELISARIUS_DATA_DIR", None)
    env.pop("BELISARIUS_DB", None)
    if env_extra:
        env.update(env_extra)
    cmd = [sys.executable, str(BIN)]
    if data_dir:
        cmd += ["--data-dir", str(data_dir)]
    cmd += list(args)
    return subprocess.run(cmd, capture_output=True, text=True, env=env, cwd=ROOT)


class Sandbox(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="belisarius-test-"))
        self.data = self.tmp / "data"
        shutil.copytree(ROOT / "data" / "entries", self.data / "entries")
        r = run("build", data_dir=self.data)
        self.assertEqual(r.returncode, 0, r.stderr)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def entry_path(self, eid):
        return next((self.data / "entries").rglob(f"{eid}.json"))


class TestBuildAndQuery(Sandbox):
    def test_build_outputs(self):
        self.assertTrue((self.data / "db" / "belisarius.sqlite").is_file())
        d = json.loads((self.data / "db" / "dictionary.json").read_text())
        self.assertEqual(d["count"], 45)
        ids = [e["id"] for e in d["entries"]]
        self.assertEqual(ids, sorted(ids))

    def test_db_tables(self):
        con = sqlite3.connect(self.data / "db" / "belisarius.sqlite")
        names = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type IN ('table')")}
        for t in ("entries", "entry_languages", "entry_iface", "entry_props", "entry_tags", "entries_fts"):
            self.assertIn(t, names)
        self.assertEqual(con.execute("SELECT count(*) FROM entry_iface").fetchone()[0] > 13, True)
        kinds = {r[0] for r in con.execute("SELECT DISTINCT kind FROM entries")}
        self.assertTrue(kinds <= {"external_library", "external_tool", "dataset_vectors"})
        con.close()

    def test_search_fts_json(self):
        r = run("search", "lattice", "--json", data_dir=self.data)
        self.assertEqual(r.returncode, 0, r.stderr)
        res = json.loads(r.stdout)
        ids = {e["id"] for e in res}
        self.assertIn("fplll", ids)
        self.assertIn("flint", ids)
        for e in res:
            self.assertEqual(set(e["spec"]), {"op", "in", "out", "cost", "props"})
            self.assertIn("iface", e)

    def test_search_lp(self):
        r = run("search", "LP", "--json", data_dir=self.data)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("highs", {e["id"] for e in json.loads(r.stdout)})

    def test_search_filters(self):
        r = run("search", "lattice", "--domain", "mathematics", "--json", data_dir=self.data)
        res = json.loads(r.stdout)
        self.assertTrue(res and all(e["domain"] == "mathematics" for e in res))
        r = run("search", "lattice", "--lang", "c++", "--json", data_dir=self.data)
        res = json.loads(r.stdout)
        self.assertTrue(res and all(any(l.lower() == "c++" for l in e["languages"]) for e in res))
        r = run("list", "--prop", "ct", "--json", data_dir=self.data)
        res = json.loads(r.stdout)
        self.assertEqual([e["id"] for e in res], ["mldsa-native"])
        r = run("list", "--iface", "rust_crate", "--json", data_dir=self.data)
        res = json.loads(r.stdout)
        self.assertEqual(sorted(e["id"] for e in res), ["arkworks-algebra", "ast-grep", "axum", "clap", "gitoxide", "project-olympus", "reqwest", "sem-core", "serde-json", "tiktoken-rs"])
        r = run("search", "solver", "--iface", "smtlib2", "--json", data_dir=self.data)
        self.assertEqual([e["id"] for e in json.loads(r.stdout)], ["z3"])
        r = run("list", "--kind", "dataset_vectors", "--json", data_dir=self.data)
        self.assertEqual([e["id"] for e in json.loads(r.stdout)], ["wycheproof"])
        r = run("list", "--license", "mit", "--json", data_dir=self.data)
        self.assertTrue(all("MIT" in e["license"] for e in json.loads(r.stdout)))

    def test_get(self):
        r = run("get", "highs", "--json", data_dir=self.data)
        self.assertEqual(r.returncode, 0, r.stderr)
        e = json.loads(r.stdout)
        self.assertEqual(e["spec"]["op"], "min c^T x s.t. l<=Ax<=u, x_I in Z (LP|MIP|QP)")
        self.assertIn("cpp_lib", e["iface"])
        r = run("get", "does-not-exist", data_dir=self.data)
        self.assertNotEqual(r.returncode, 0)

    def test_stats(self):
        r = run("stats", "--json", data_dir=self.data)
        s = json.loads(r.stdout)
        self.assertEqual(s["total"], 45)
        self.assertEqual(s["by_kind"], {"dataset_vectors": 1, "external_library": 37, "external_tool": 7})
        self.assertIn("by_iface", s)

    def test_compact_output(self):
        r = run("list", data_dir=self.data)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(len(r.stdout.strip().splitlines()), 45)
        self.assertIn("iface:", r.stdout)


class TestSql(Sandbox):
    def test_sql_select_join(self):
        r = run("sql", "SELECT e.id, i.iface FROM entries e JOIN entry_iface i ON i.entry_id = e.id "
                "WHERE i.iface = 'rust_crate' ORDER BY e.id", "--json", data_dir=self.data)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout), [
            {"id": eid, "iface": "rust_crate"}
            for eid in ("arkworks-algebra", "ast-grep", "axum", "clap", "gitoxide", "project-olympus", "reqwest", "sem-core", "serde-json", "tiktoken-rs")
        ])
        r = run("sql", "WITH c AS (SELECT domain, count(*) n FROM entries GROUP BY domain) SELECT * FROM c",
                data_dir=self.data)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("domain | n", r.stdout)

    def test_sql_rejects_mutation(self):
        for stmt in ("DELETE FROM entries", "UPDATE entries SET name='x'", "DROP TABLE entries",
                     "INSERT INTO meta VALUES ('a','b')", "WITH x AS (SELECT 1) DELETE FROM entries",
                     "SELECT 1; DELETE FROM entries", "PRAGMA writable_schema = ON",
                     "ATTACH DATABASE ':memory:' AS m"):
            r = run("sql", stmt, data_dir=self.data)
            self.assertNotEqual(r.returncode, 0, stmt)
            self.assertIn("read-only", r.stderr, stmt)
        con = sqlite3.connect(self.data / "db" / "belisarius.sqlite")
        self.assertEqual(con.execute("SELECT count(*) FROM entries").fetchone()[0], 45)
        con.close()


class TestAddAndCheck(Sandbox):
    def new_entry(self, **over):
        e = json.loads(self.entry_path("flint").read_text())
        e["id"] = "gmp-test"
        e.update(over)
        p = self.tmp / "new.json"
        p.write_text(json.dumps(e))
        return p

    def test_add(self):
        p = self.new_entry()
        r = run("add", str(p), data_dir=self.data)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((self.data / "entries" / "mathematics" / "gmp-test.json").is_file())
        r = run("get", "gmp-test", "--json", data_dir=self.data)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(run("check", data_dir=self.data).returncode, 0)

    def test_add_rejects_prose(self):
        p = self.new_entry(description="A prose description.")
        r = run("add", str(p), data_dir=self.data)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("prose field forbidden", r.stderr)

    def test_check_ok(self):
        r = run("check", data_dir=self.data)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("check: ok", r.stdout)

    def _mutate_and_check(self, eid, fn):
        p = self.entry_path(eid)
        e = json.loads(p.read_text())
        fn(e)
        p.write_text(json.dumps(e))
        return run("check", data_dir=self.data)

    def test_reject_summary(self):
        r = self._mutate_and_check("z3", lambda e: e.__setitem__("summary", "text"))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("prose field forbidden", r.stdout)

    def test_reject_nested_description(self):
        r = self._mutate_and_check("z3", lambda e: e["spec"].__setitem__("description", "text"))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("prose field forbidden", r.stdout)

    def test_reject_long_op(self):
        r = self._mutate_and_check("z3", lambda e: e["spec"].__setitem__("op", "x" * 161))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("spec.op length", r.stdout)

    def test_reject_missing_iface(self):
        r = self._mutate_and_check("z3", lambda e: e.pop("iface"))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("missing required field 'iface'", r.stdout)

    def test_reject_unknown_iface(self):
        r = self._mutate_and_check("z3", lambda e: e.__setitem__("iface", ["fortran_mod"]))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("iface unknown value", r.stdout)

    def test_reject_local_algorithm_kind(self):
        r = self._mutate_and_check("z3", lambda e: e.__setitem__("kind", "local_algorithm"))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("invalid kind", r.stdout)

    def test_reject_bad_prop(self):
        r = self._mutate_and_check("z3", lambda e: e["spec"].__setitem__("props", ["fast"]))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("unknown flag", r.stdout)

    def test_duplicate_id(self):
        src = self.entry_path("flint")
        shutil.copy(src, src.parent / "flint-copy.json")
        r = run("check", data_dir=self.data)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("duplicate id", r.stdout)

    def test_stale_db(self):
        p = self.entry_path("flint")
        e = json.loads(p.read_text())
        e["tags"].append("extra-tag")
        p.write_text(json.dumps(e))
        r = run("check", data_dir=self.data)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("stale", r.stdout)


class TestPathsAndRepo(unittest.TestCase):
    def test_env_data_dir(self):
        tmp = Path(tempfile.mkdtemp(prefix="belisarius-env-"))
        try:
            shutil.copytree(ROOT / "data" / "entries", tmp / "entries")
            r = run("build", env_extra={"BELISARIUS_DATA_DIR": str(tmp)})
            self.assertEqual(r.returncode, 0, r.stderr)
            r = run("stats", "--json", env_extra={"BELISARIUS_DATA_DIR": str(tmp)})
            self.assertEqual(json.loads(r.stdout)["total"], 45)
            db = tmp / "custom.sqlite"
            r = run("build", env_extra={"BELISARIUS_DATA_DIR": str(tmp), "BELISARIUS_DB": str(db)})
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue(db.is_file())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_repo_entries_valid_and_no_prose(self):
        loaded, errs = validator.load_entries(ROOT / "data" / "entries")
        self.assertEqual(errs, [])
        self.assertEqual(len(loaded), 45)
        for path, e in loaded:
            self.assertEqual(validator.validate_entry(e, str(path)), [], path)
            self.assertNotIn("summary", e)
            self.assertNotIn("description", e)
            self.assertTrue(e["repo_url"].startswith("https://"))

    def test_no_local_c_sources(self):
        for d in ("include", "src", "tests/c"):
            self.assertFalse((ROOT / d).exists(), d)
        self.assertFalse((ROOT / "Makefile").exists())
        self.assertFalse((ROOT / ".github" / "workflows").exists())

    def test_schema_files(self):
        s = json.loads((ROOT / "schema" / "entry.schema.json").read_text())
        self.assertIn("iface", s["required"])
        self.assertEqual(s["properties"]["kind"]["enum"], ["external_library", "external_tool", "dataset_vectors"])
        ddl = (ROOT / "schema" / "belisarius.sql").read_text()
        for t in ("entries", "entry_languages", "entry_iface", "entry_props", "entry_tags", "entries_fts"):
            self.assertIn(t, ddl)

    def test_web_dictionary_matches_compiled_catalog(self):
        compiled = (ROOT / "data" / "db" / "dictionary.json").read_bytes()
        web = (ROOT / "web" / "data" / "dictionary.json").read_bytes()
        self.assertEqual(web, compiled)
        data = json.loads(web)
        self.assertEqual(data["count"], 45)
        self.assertEqual(len(data["entries"]), 45)
        self.assertTrue(all(e.get("status") == "verified" for e in data["entries"]))

    def test_project_belisarius_searchable_and_verified(self):
        r = run("search", "project-belisarius", "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        hits = json.loads(r.stdout)
        self.assertIn("project-belisarius", {e["id"] for e in hits})
        got = run("get", "project-belisarius", "--json")
        self.assertEqual(got.returncode, 0, got.stderr)
        entry = json.loads(got.stdout)
        self.assertEqual(entry["id"], "project-belisarius")
        self.assertEqual(entry["status"], "verified")
        self.assertEqual(entry["domain"], "systems_tooling")
        self.assertEqual(entry["kind"], "external_tool")

    def test_public_domain_benchmark_entries_searchable_and_verified(self):
        expected = {
            "sqlite-arch": ("databases", "external_library"),
            "fips-180-4": ("cryptography", "external_library"),
            "fips-197": ("cryptography", "external_tool"),
        }
        for eid, (domain, kind) in expected.items():
            r = run("search", eid, "--json")
            self.assertEqual(r.returncode, 0, r.stderr)
            hits = json.loads(r.stdout)
            self.assertIn(eid, {e["id"] for e in hits})
            got = run("get", eid, "--json")
            self.assertEqual(got.returncode, 0, got.stderr)
            entry = json.loads(got.stdout)
            self.assertEqual(entry["id"], eid)
            self.assertEqual(entry["status"], "verified")
            self.assertEqual(entry["domain"], domain)
            self.assertEqual(entry["kind"], kind)


if __name__ == "__main__":
    unittest.main()
