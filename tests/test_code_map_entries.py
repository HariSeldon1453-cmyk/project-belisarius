
import copy
import json
import re
import sqlite3
import unittest

from test_belisarius import ROOT, Sandbox, run
from belisarius import validator

LEGACY = {
    "arkworks-algebra", "mldsa-native", "project-olympus", "wycheproof", "zstd",
    "z3", "igraph", "flint", "fplll", "ntl", "highs", "hyperfine", "ripgrep",
}
NEW = {
    "py-tree-sitter": ("tree_sitter/__init__.pyi", "Parser, Query"),
    "ast-grep": ("crates/core/src/node.rs", "Node::find_all"),
    "sem-core": ("crates/sem-core/src/parser/graph.rs", "EntityGraph::build, compute_history_analytics"),
    "rustworkx": ("src/link_analysis.rs", "pagerank"),
    "networkx": ("networkx/algorithms/link_analysis/pagerank_alg.py", "pagerank"),
    "lizard": ("lizard_core/analysis.py", "analyze"),
    "pydriller": ("pydriller/repository.py", "Repository.traverse_commits"),
    "gitoxide": ("gix-diff/src/tree_with_rewrites/function.rs", "diff"),
    "tiktoken": ("tiktoken/registry.py", "get_encoding"),
    "tiktoken-rs": ("tiktoken-rs/src/tiktoken_ext/openai_public.rs", "cl100k_base, o200k_base"),
    "pymoo": ("pymoo/util/nds/non_dominated_sorting.py", "NonDominatedSorting"),
    "kneed": ("kneed/knee_locator.py", "KneeLocator"),
    "paretoset": ("paretoset/user_interface.py", "paretoset, paretorank"),
}
FIELDS = ("core_path", "core_symbol", "source_tier", "status", "version_pin",
          "license_checked_at", "role", "io_contract", "verified_by")


class TestCodeMapEntries(Sandbox):
    def load(self, eid):
        return json.loads(self.entry_path(eid).read_text())

    def query(self, *args):
        r = run(*args, "--json", data_dir=self.data)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return json.loads(r.stdout)

    def test_schema_fields_are_optional(self):
        schema = json.loads((ROOT / "schema" / "entry.schema.json").read_text())
        for field in FIELDS:
            self.assertIn(field, schema["properties"])
            self.assertNotIn(field, schema["required"])
            self.assertIn(field, validator.OPTIONAL)
        self.assertEqual(schema["properties"]["source_tier"]["enum"], validator.SOURCE_TIERS)
        self.assertEqual(schema["properties"]["status"]["enum"], validator.STATUSES)
        self.assertEqual(schema["properties"]["verified_by"]["enum"], validator.VERIFIED_BY)

    def test_legacy_entries_remain_valid(self):
        self.assertEqual(len(LEGACY), 13)
        with sqlite3.connect(self.data / "db" / "belisarius.sqlite") as con:
            for eid in sorted(LEGACY):
                with self.subTest(eid=eid):
                    e = self.load(eid)
                    self.assertEqual(validator.validate_entry(e), [])
                    self.assertEqual(self.query("get", eid), e)
                    self.assertEqual(e["status"], "verified")
                    for field in FIELDS:
                        if field == "status":
                            continue
                        self.assertNotIn(field, e)
                    row = con.execute(
                        "SELECT " + ",".join(FIELDS) + " FROM entries WHERE id=?", (eid,)
                    ).fetchone()
                    expected = tuple("verified" if field == "status" else None for field in FIELDS)
                    self.assertEqual(row, expected)

    def test_new_entries_round_trip(self):
        dictionary = json.loads((self.data / "db" / "dictionary.json").read_text())
        compiled = {e["id"]: e for e in dictionary["entries"]}
        with sqlite3.connect(self.data / "db" / "belisarius.sqlite") as con:
            con.row_factory = sqlite3.Row
            for eid, (path, symbol) in NEW.items():
                with self.subTest(eid=eid):
                    e = self.load(eid)
                    self.assertEqual((e["core_path"], e["core_symbol"]), (path, symbol))
                    self.assertIn(e["source_tier"], validator.SOURCE_TIERS)
                    self.assertEqual(e["status"], "verified")
                    self.assertEqual(e["verified_by"], "direct_read")
                    self.assertEqual(e["license_checked_at"], "2026-12-29")
                    self.assertEqual(validator.validate_entry(e), [])
                    self.assertEqual(compiled[eid], e)
                    self.assertEqual(self.query("get", eid), e)
                    row = con.execute("SELECT * FROM entries WHERE id=?", (eid,)).fetchone()
                    for field in FIELDS:
                        self.assertEqual(row[field], e[field], field)
                    if eid in ("sem-core", "gitoxide", "tiktoken-rs"):
                        self.assertIn("secondary_rust_alt", e["role"].split(", "))

    def test_invalid_optional_fields_rejected(self):
        base = self.load("pymoo")
        invalid = {
            "core_path": ["", None, 3, "/etc/passwd", "../x.py", "a/../x.py", "a\\b", "a\nb"],
            "core_symbol": ["", None, [], "two words of prose", "Parser,", "a\nb"],
            "source_tier": ["", None, "tier4", 1],
            "status": ["", None, "assembled"],
            "version_pin": ["", None, 1, "v1 v2"],
            "license_checked_at": ["", None, "2026-02-30", "29-12-2026"],
            "role": ["", None, "natural language prose"],
            "io_contract": ["", None, "no mapping", "a -> b\nc"],
            "verified_by": ["", None, "unknown"],
        }
        schema = json.loads((ROOT / "schema" / "entry.schema.json").read_text())
        for field, values in invalid.items():
            for value in values:
                with self.subTest(field=field, value=value):
                    e = copy.deepcopy(base)
                    e[field] = value
                    self.assertTrue(validator.validate_entry(e))
                    spec = schema["properties"][field]
                    if isinstance(value, str) and value:
                        schema_ok = True
                        if "enum" in spec and value not in spec["enum"]:
                            schema_ok = False
                        if "pattern" in spec and not re.search(spec["pattern"], value):
                            schema_ok = False
                        if field != "license_checked_at" or value != "2026-02-30":
                            self.assertFalse(schema_ok)

    def test_valid_enum_values_and_partial_fields(self):
        base = self.load("flint")
        for field, values in (
            ("source_tier", validator.SOURCE_TIERS),
            ("status", validator.STATUSES),
            ("verified_by", validator.VERIFIED_BY),
        ):
            for value in values:
                e = dict(base, **{field: value})
                self.assertEqual(validator.validate_entry(e), [])

    def test_sql_constraints(self):
        with sqlite3.connect(self.data / "db" / "belisarius.sqlite") as con:
            for field, value in (
                ("source_tier", "tier4"), ("status", "assembled"),
                ("verified_by", "unknown"), ("core_path", ""),
            ):
                with self.subTest(field=field):
                    with self.assertRaises(sqlite3.IntegrityError):
                        con.execute(f"UPDATE entries SET {field}=? WHERE id='pymoo'", (value,))

    def test_search_new_entries(self):
        cases = {
            "pareto": {"pymoo", "kneed", "paretoset"},
            "pagerank": {"networkx", "rustworkx"},
            "tree-sitter": {"py-tree-sitter", "ast-grep", "sem-core"},
            "tiktoken": {"tiktoken", "tiktoken-rs"},
        }
        for query, expected in cases.items():
            with self.subTest(query=query):
                ids = {e["id"] for e in self.query("search", query)}
                self.assertTrue(expected <= ids, (query, ids))

    def test_fts_indexes_dedicated_fields(self):
        e = self.load("flint")
        e.update(core_path="unique_location/core.c", core_symbol="UniqueCore::unique_symbol",
                 source_tier="tier3_specialized", role="unique_role", io_contract="int -> int")
        self.entry_path("flint").write_text(json.dumps(e))
        r = run("build", data_dir=self.data)
        self.assertEqual(r.returncode, 0, r.stderr)
        for query in ("unique_location", "unique_symbol", "unique_role"):
            self.assertEqual([x["id"] for x in self.query("search", query)], ["flint"])
        with sqlite3.connect(self.data / "db" / "belisarius.sqlite") as con:
            for field in ("core_path", "core_symbol", "source_tier", "role", "io_contract"):
                value = e[field]
                tokens = re.findall(r"\w+", value)
                match = field + " : " + " ".join('"' + t + '"' for t in tokens)
                rows = con.execute("SELECT id FROM entries_fts WHERE entries_fts MATCH ?", (match,)).fetchall()
                self.assertIn(("flint",), rows)

    def test_filters_and_text_output(self):
        verified = self.query("list", "--status", "verified")
        self.assertTrue(set(NEW) <= {e["id"] for e in verified})
        self.assertEqual(self.query("list", "--status", "candidate"), [])
        specialized = self.query("list", "--source-tier", "tier3_specialized")
        self.assertEqual({e["id"] for e in specialized}, {"kneed", "paretoset"})
        filtered = self.query("search", "pagerank", "--source-tier", "tier1_canonical", "--status", "verified")
        self.assertEqual([e["id"] for e in filtered], ["networkx"])
        r = run("get", "pymoo", data_dir=self.data)
        self.assertEqual(r.returncode, 0, r.stderr)
        for field in FIELDS:
            self.assertIn(f"{field}: ", r.stdout)

    def test_add_rejects_invalid_metadata(self):
        e = self.load("pymoo")
        e["id"] = "invalid-test"
        e["source_tier"] = "tier4"
        p = self.tmp / "invalid.json"
        p.write_text(json.dumps(e))
        r = run("add", str(p), data_dir=self.data)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("invalid source_tier", r.stderr)
        self.assertFalse((self.data / "entries" / e["domain"] / "invalid-test.json").exists())


if __name__ == "__main__":
    unittest.main()
