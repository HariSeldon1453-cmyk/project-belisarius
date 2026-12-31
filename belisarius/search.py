"""Search engine: query semantics over a StorageBackend (no SQLite internals, no CLI)."""

from __future__ import annotations

import json

from .storage import StorageBackend


class SearchEngine:
    def __init__(self, storage: StorageBackend):
        self.storage = storage

    @staticmethod
    def filters(domain=None, lang=None, kind=None, prop=None, license=None, iface=None, source_tier=None, status=None) -> dict:
        return {k: v for k, v in {
            "domain": domain, "lang": lang, "kind": kind, "prop": prop, "license": license, "iface": iface,
            "source_tier": source_tier, "status": status,
        }.items() if v}

    def search(self, query: str, **flt) -> list[dict]:
        return self.storage.search_raw(query, self.filters(**flt))

    def list(self, **flt) -> list[dict]:
        return self.storage.list(self.filters(**flt))

    def get(self, entry_id: str) -> dict | None:
        return self.storage.get(entry_id)

    def stats(self) -> dict:
        return self.storage.stats()

    def sql(self, statement: str):
        return self.storage.query_sql(statement)

    # ---------- compact semi-formal rendering ----------
    @staticmethod
    def compact(e: dict) -> str:
        s = e["spec"]
        return "\t".join((
            e["id"], e["kind"], e["domain"], ",".join(e["languages"]),
            "iface:" + ",".join(e["iface"]),
            s["op"], "in:" + s["in"], "out:" + s["out"], s["cost"],
            "[" + ",".join(s["props"]) + "]",
        ))

    @staticmethod
    def compact_full(e: dict) -> str:
        s = e["spec"]
        lines = [
            f"id: {e['id']}",
            f"name: {e['name']}",
            f"kind: {e['kind']}",
            f"domain: {e['domain']}",
            f"languages: {','.join(e['languages'])}",
            f"iface: {','.join(e['iface'])}",
            f"license: {e['license']}",
            f"visibility: {e['visibility']}",
            f"spec.op: {s['op']}",
            f"spec.in: {s['in']}",
            f"spec.out: {s['out']}",
            f"spec.cost: {s['cost']}",
            f"spec.props: [{','.join(s['props'])}]",
            "entry: " + " ".join(f"{k}={v}" for k, v in sorted(e["entry"].items())),
            f"build_or_install: {e['build_or_install']}",
            f"tags: {','.join(e['tags'])}",
            f"last_verified: {e['last_verified']}",
        ]
        for k in ("repo_url", "core_path", "core_symbol", "source_tier", "status", "version_pin",
              "license_checked_at", "role", "io_contract", "verified_by", "symbols", "refs", "probe"):
            if k in e:
                v = e[k]
                if isinstance(v, list):
                    rendered = ",".join(v)
                elif isinstance(v, dict):
                    rendered = json.dumps(v, sort_keys=True, ensure_ascii=True)
                else:
                    rendered = v
                lines.append(f"{k}: {rendered}")
        return "\n".join(lines)
