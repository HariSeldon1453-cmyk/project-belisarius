"""FTS5 porter stemming: morphological queries must hit indexed catalog tokens."""

import json
import unittest

from test_belisarius import Sandbox, run


class TestSearchMorphology(Sandbox):
    def _ids(self, query):
        r = run("search", query, "--json", data_dir=self.data)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return {e["id"] for e in json.loads(r.stdout)}

    def test_tokenize_matches_tiktoken(self):
        ids = self._ids("tokenize")
        self.assertIn("tiktoken", ids)
        self.assertIn("tiktoken-rs", ids)

    def test_graph_matches_graph_libraries(self):
        ids = self._ids("graph")
        self.assertTrue({"networkx", "igraph", "rustworkx"} <= ids)

    def test_http_matches_http_entries(self):
        ids = self._ids("http")
        self.assertTrue({"httpx", "curl", "reqwest"} <= ids)

    def test_json_matches_json_entries(self):
        ids = self._ids("json")
        self.assertTrue({"orjson", "jq", "serde-json"} <= ids)


if __name__ == "__main__":
    unittest.main()
