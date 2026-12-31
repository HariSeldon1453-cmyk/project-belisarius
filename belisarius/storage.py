"""Storage layer: StorageBackend interface + SQLiteStorage implementation.

Decoupled from search logic and CLI. Swap by implementing StorageBackend."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from abc import ABC, abstractmethod
from pathlib import Path

SCHEMA_VERSION = "1"

# Dictionary API-drift status stored in entries.status:
# candidate | verified | degraded | quarantined | rejected.
# This is whether the pinned upstream API/license/symbol still matches source,
# and is strictly separate from Archimedes workflow run health.
DICTIONARY_STATUSES = ("candidate", "verified", "degraded", "quarantined", "rejected")


class StorageError(Exception):
    pass


class ReadOnlyViolation(StorageError):
    pass


class StorageBackend(ABC):
    """Abstract storage contract used by SearchEngine."""

    @abstractmethod
    def build(self, records: list[tuple[str, dict]], source_digest: str, verbatim: list[tuple[str, str, str, str]] | None = None, failure_patterns: list[tuple[str, str, str, str, str]] | None = None) -> None: ...

    @abstractmethod
    def exists(self) -> bool: ...

    @abstractmethod
    def get(self, entry_id: str) -> dict | None: ...

    @abstractmethod
    def list(self, filters: dict | None = None) -> list[dict]: ...

    @abstractmethod
    def search_raw(self, query: str, filters: dict | None = None) -> list[dict]: ...

    @abstractmethod
    def stats(self) -> dict: ...

    @abstractmethod
    def query_sql(self, sql: str) -> tuple[list[str], list[list]]: ...

    @abstractmethod
    def meta(self) -> dict: ...


# Longer tokens first so "!ct" is rewritten before "ct", and "c^T" before leftover pieces.
SEARCH_TOKEN_MAP = (
    ("!ct", "not_ct"),
    ("c^T", "c_transpose"),
    ("->", "maps_to"),
    ("<-", "assigned_from"),
    ("::", "_"),
)


def normalize_search_text(text: str) -> str:
    """Rewrite notation tokens, then keep original word pieces from the stripped text."""
    raw = text or ""
    mapped = raw
    stripped = raw
    for src, dst in SEARCH_TOKEN_MAP:
        # "::" -> "_" joins identifier pieces; other maps become standalone tokens.
        mapped = mapped.replace(src, dst if src == "::" else f" {dst} ")
        stripped = stripped.replace(src, " " if src != "::" else " ")
    tokens: list[str] = []
    seen: set[str] = set()
    for tok in re.findall(r"\w+", mapped, flags=re.UNICODE) + re.findall(r"\w+", stripped, flags=re.UNICODE):
        if tok not in seen:
            seen.add(tok)
            tokens.append(tok)
    return " ".join(tokens)


def fts_query(query: str) -> str:
    tokens = normalize_search_text(query).split()
    return " ".join('"' + t.replace('"', '""') + '"' for t in tokens)


def entry_search_text(e: dict, symbols: list[str]) -> str:
    spec = e["spec"]
    parts = [
        e["id"], e["name"], e["domain"], e["kind"], " ".join(e["languages"]),
        spec["op"], spec["in"], spec["out"], spec["cost"], " ".join(spec["props"]),
        " ".join(e["iface"]), " ".join(e["tags"]), " ".join(symbols),
        " ".join(str(v) for v in e["entry"].values()),
        e.get("core_path", "") or "", e.get("core_symbol", "") or "",
        e.get("source_tier", "") or "", e.get("role", "") or "",
        e.get("io_contract", "") or "",
    ]
    return normalize_search_text(" ".join(parts))


class SQLiteStorage(StorageBackend):
    def __init__(self, db_path: Path, ddl_path: Path, dictionary_path: Path | None = None):
        self.db_path = Path(db_path)
        self.ddl_path = Path(ddl_path)
        self.dictionary_path = Path(dictionary_path) if dictionary_path else self.db_path.parent / "dictionary.json"

    # ---------- helpers ----------
    def exists(self) -> bool:
        return self.db_path.is_file()

    def _connect_ro(self) -> sqlite3.Connection:
        if not self.exists():
            raise StorageError(f"db not found: {self.db_path} (run: belisarius build)")
        uri = self.db_path.resolve().as_uri() + "?mode=ro"
        con = sqlite3.connect(uri, uri=True)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA query_only = ON")
        return con

    @staticmethod
    def _row_entry(row) -> dict:
        return json.loads(row["raw_json"])

    @staticmethod
    def _filter_sql(filters: dict | None, alias: str = "e") -> tuple[list[str], list]:
        filters = filters or {}
        where: list[str] = []
        args: list = []
        if filters.get("domain"):
            where.append(f"{alias}.domain = ?")
            args.append(filters["domain"])
        if filters.get("kind"):
            where.append(f"{alias}.kind = ?")
            args.append(filters["kind"])
        if filters.get("source_tier"):
            where.append(f"{alias}.source_tier = ?")
            args.append(filters["source_tier"])
        if filters.get("status"):
            where.append(f"{alias}.status = ?")
            args.append(filters["status"])
        if filters.get("license"):
            where.append(f"instr(lower({alias}.license), lower(?)) > 0")
            args.append(filters["license"])
        if filters.get("lang"):
            where.append(
                f"EXISTS (SELECT 1 FROM entry_languages l WHERE l.entry_id = {alias}.id AND lower(l.language) = lower(?))"
            )
            args.append(filters["lang"])
        if filters.get("iface"):
            where.append(f"EXISTS (SELECT 1 FROM entry_iface i WHERE i.entry_id = {alias}.id AND i.iface = ?)")
            args.append(filters["iface"])
        if filters.get("prop"):
            where.append(f"EXISTS (SELECT 1 FROM entry_props p WHERE p.entry_id = {alias}.id AND p.prop = ?)")
            args.append(filters["prop"])
        return where, args

    # ---------- write ----------
    def build(self, records: list[tuple[str, dict]], source_digest: str, verbatim: list[tuple[str, str, str, str]] | None = None, failure_patterns: list[tuple[str, str, str, str, str]] | None = None) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.db_path.with_suffix(".sqlite.tmp")
        if tmp.exists():
            tmp.unlink()
        con = sqlite3.connect(tmp)
        try:
            con.executescript(self.ddl_path.read_text(encoding="utf-8"))
            for source_path, e in sorted(records, key=lambda r: r[1]["id"]):
                spec = e["spec"]
                con.execute(
                    "INSERT INTO entries (id,name,kind,domain,license,visibility,spec_op,spec_in,spec_out,spec_cost,"
                    "entry_json,build_or_install,repo_url,last_verified,source_path,raw_json,core_path,core_symbol,source_tier,status,version_pin,license_checked_at,role,io_contract,verified_by)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        e["id"], e["name"], e["kind"], e["domain"], e["license"], e["visibility"],
                        spec["op"], spec["in"], spec["out"], spec["cost"],
                        json.dumps(e["entry"], sort_keys=True), e["build_or_install"], e.get("repo_url"),
                        e["last_verified"], source_path, json.dumps(e, sort_keys=True, ensure_ascii=True),
                        e.get("core_path"), e.get("core_symbol"), e.get("source_tier"),
                        e.get("status"), e.get("version_pin"), e.get("license_checked_at"),
                        e.get("role"), e.get("io_contract"), e.get("verified_by"),
                    ),
                )
                con.executemany("INSERT INTO entry_languages VALUES (?,?)", [(e["id"], x) for x in e["languages"]])
                con.executemany("INSERT INTO entry_iface VALUES (?,?)", [(e["id"], x) for x in e["iface"]])
                con.executemany("INSERT INTO entry_props VALUES (?,?)", [(e["id"], x) for x in spec["props"]])
                con.executemany("INSERT INTO entry_tags VALUES (?,?)", [(e["id"], x) for x in e["tags"]])
                syms = list(e.get("symbols", []) or [])
                esym = e["entry"].get("symbol")
                if esym and esym not in syms:
                    syms.append(esym)
                con.executemany("INSERT INTO entry_symbols VALUES (?,?)", [(e["id"], x) for x in syms])
                con.execute(
                    "INSERT INTO entries_fts (id,name,domain,kind,languages,spec_op,spec_in,spec_out,spec_cost,props,iface,tags,symbols,entry_text,core_path,core_symbol,source_tier,role,io_contract,search_text)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        e["id"], e["name"], e["domain"], e["kind"], " ".join(e["languages"]),
                        spec["op"], spec["in"], spec["out"], spec["cost"], " ".join(spec["props"]), " ".join(e["iface"]),
                        " ".join(e["tags"]), " ".join(syms), " ".join(str(v) for v in e["entry"].values()),
                        e.get("core_path", ""), e.get("core_symbol", ""), e.get("source_tier", ""),
                        e.get("role", ""), e.get("io_contract", ""),
                        entry_search_text(e, syms),
                    ),
                )
            for vid, source_path, body, sha256 in verbatim or []:
                con.execute(
                    "INSERT INTO verbatim_records (id, source_path, body, sha256) VALUES (?,?,?,?)",
                    (vid, source_path, body, sha256),
                )
            for slot, status, body, source_path, sha256 in failure_patterns or []:
                con.execute(
                    "INSERT INTO failure_patterns (model_slot, status, body, source_path, sha256) VALUES (?,?,?,?,?)",
                    (slot, status, body, source_path, sha256),
                )
            con.executemany(
                "INSERT INTO meta VALUES (?,?)",
                [
                    ("schema_version", SCHEMA_VERSION),
                    ("source_digest", source_digest),
                    ("entry_count", str(len(records))),
                    ("verbatim_count", str(len(verbatim or []))),
                    ("failure_pattern_count", str(len(failure_patterns or []))),
                ],
            )
            con.commit()
        finally:
            con.close()
        tmp.replace(self.db_path)
        self._write_dictionary(records, source_digest)

    def _write_dictionary(self, records: list[tuple[str, dict]], source_digest: str) -> None:
        doc = {
            "schema_version": SCHEMA_VERSION,
            "source_digest": source_digest,
            "count": len(records),
            "entries": [e for _, e in sorted(records, key=lambda r: r[1]["id"])],
        }
        self.dictionary_path.parent.mkdir(parents=True, exist_ok=True)
        self.dictionary_path.write_text(json.dumps(doc, indent=2, sort_keys=True, ensure_ascii=True) + "\n", encoding="utf-8")

    # ---------- read ----------
    def meta(self) -> dict:
        con = self._connect_ro()
        try:
            return {r["key"]: r["value"] for r in con.execute("SELECT key, value FROM meta")}
        finally:
            con.close()

    def get(self, entry_id: str) -> dict | None:
        con = self._connect_ro()
        try:
            row = con.execute("SELECT raw_json FROM entries WHERE id = ?", (entry_id,)).fetchone()
            return self._row_entry(row) if row else None
        finally:
            con.close()

    def list(self, filters: dict | None = None) -> list[dict]:
        where, args = self._filter_sql(filters)
        sql = "SELECT e.raw_json FROM entries e"
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY e.domain, e.id"
        con = self._connect_ro()
        try:
            return [self._row_entry(r) for r in con.execute(sql, args)]
        finally:
            con.close()

    def search_raw(self, query: str, filters: dict | None = None) -> list[dict]:
        fq = fts_query(query)
        if not fq:
            return []
        where, args = self._filter_sql(filters)
        col_match = " AND ".join(f'search_text : {tok}' for tok in fq.split())
        sql = (
            "SELECT e.raw_json, bm25(entries_fts) AS rank FROM entries_fts "
            "JOIN entries e ON e.id = entries_fts.id WHERE entries_fts MATCH ?"
        )
        params: list = [col_match]
        if where:
            sql += " AND " + " AND ".join(where)
            params.extend(args)
        sql += " ORDER BY rank, e.id"
        con = self._connect_ro()
        try:
            return [self._row_entry(r) for r in con.execute(sql, params)]
        except sqlite3.OperationalError as ex:
            raise StorageError(f"search failed: {ex}") from ex
        finally:
            con.close()

    def stats(self) -> dict:
        con = self._connect_ro()
        try:
            def group(sql: str) -> dict:
                return {r[0]: r[1] for r in con.execute(sql)}
            return {
                "total": con.execute("SELECT count(*) FROM entries").fetchone()[0],
                "by_domain": group("SELECT domain, count(*) FROM entries GROUP BY domain ORDER BY domain"),
                "by_kind": group("SELECT kind, count(*) FROM entries GROUP BY kind ORDER BY kind"),
                "by_language": group("SELECT language, count(*) FROM entry_languages GROUP BY language ORDER BY language"),
                "by_iface": group("SELECT iface, count(*) FROM entry_iface GROUP BY iface ORDER BY iface"),
                "by_prop": group("SELECT prop, count(*) FROM entry_props GROUP BY prop ORDER BY prop"),
            }
        finally:
            con.close()

    # ---------- read-only SQL ----------
    _READ_ACTIONS = None

    def query_sql(self, sql: str) -> tuple[list[str], list[list]]:
        stripped = re.sub(r"^(?:\s+|--[^\n]*\n?|/\*.*?\*/)+", "", sql, flags=re.S)
        first = re.match(r"[A-Za-z]+", stripped)
        kw = first.group(0).upper() if first else ""
        if kw not in ("SELECT", "WITH"):
            raise ReadOnlyViolation(f"read-only: statement '{kw or '?'}' rejected (SELECT/WITH only)")
        body = stripped.rstrip().rstrip(";")
        if ";" in body:
            raise ReadOnlyViolation("read-only: multiple statements rejected")

        allowed = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE}

        def authorizer(action, a1, a2, db, trigger):
            if action in allowed:
                return sqlite3.SQLITE_OK
            if action == sqlite3.SQLITE_PRAGMA and (a1 or "").lower() in ("table_info", "table_xinfo", "data_version"):
                return sqlite3.SQLITE_OK
            return sqlite3.SQLITE_DENY

        con = self._connect_ro()
        try:
            con.set_authorizer(authorizer)
            cur = con.execute(body)
            cols = [d[0] for d in cur.description] if cur.description else []
            rows = [list(r) for r in cur.fetchall()]
            return cols, rows
        except sqlite3.DatabaseError as ex:
            msg = str(ex)
            if "not authorized" in msg or "readonly" in msg or "prohibited" in msg:
                raise ReadOnlyViolation(f"read-only: mutating or restricted statement rejected ({msg})") from ex
            raise StorageError(f"sql error: {msg}") from ex
        finally:
            con.close()


def digest_sources(entries_dir: Path, extra_files: list[Path] | None = None) -> str:
    h = hashlib.sha256()
    for p in sorted(entries_dir.rglob("*.json")):
        h.update(str(p.relative_to(entries_dir)).encode())
        h.update(b"\0")
        h.update(p.read_bytes())
        h.update(b"\0")
    for p in extra_files or []:
        h.update(p.name.encode())
        h.update(p.read_bytes())
    return h.hexdigest()


def verbatim_files(data_dir: Path) -> list[Path]:
    root = Path(data_dir) / "verbatim"
    if not root.is_dir():
        return []
    return sorted(p for p in root.rglob("*") if p.is_file())


def load_verbatim(data_dir: Path) -> list[tuple[str, str, str, str]]:
    records: list[tuple[str, str, str, str]] = []
    for path in verbatim_files(data_dir):
        raw = path.read_bytes()
        body = raw.decode("utf-8")
        records.append((path.stem, str(path.relative_to(data_dir)), body, hashlib.sha256(raw).hexdigest()))
    return records


FAILURE_SLOTS = ("grok", "claude", "gpt", "gemini", "deepseek", "other")
FAILURE_STATUSES = ("empty_ready", "populated")


def failure_pattern_files(data_dir: Path) -> list[Path]:
    root = Path(data_dir) / "failure_patterns"
    if not root.is_dir():
        return []
    return sorted(p for p in root.glob("*.json") if p.is_file())


def load_failure_patterns(data_dir: Path) -> list[tuple[str, str, str, str, str]]:
    records: list[tuple[str, str, str, str, str]] = []
    for path in failure_pattern_files(data_dir):
        raw = path.read_bytes()
        doc = json.loads(raw.decode("utf-8"))
        slot = doc.get("model_slot")
        status = doc.get("status")
        body = doc.get("body")
        if slot not in FAILURE_SLOTS or path.stem != slot:
            raise StorageError(f"failure pattern slot mismatch: {path}")
        if status not in FAILURE_STATUSES or not isinstance(body, str):
            raise StorageError(f"failure pattern invalid: {path}")
        records.append((slot, status, body, str(path.relative_to(data_dir)), hashlib.sha256(raw).hexdigest()))
    return records
