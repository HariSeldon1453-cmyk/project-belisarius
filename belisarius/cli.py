"""Thin CLI entrypoint: argument parsing, path resolution, output formatting."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

from . import validator
from .search import SearchEngine
from .lifecycle import LifecycleError, next_status
from .storage import (
    FAILURE_SLOTS,
    ReadOnlyViolation,
    SQLiteStorage,
    StorageError,
    digest_sources,
    failure_pattern_files,
    load_failure_patterns,
    load_verbatim,
    verbatim_files,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


class Paths:
    def __init__(self, data_dir: Path, db: Path):
        self.data_dir = data_dir
        self.entries_dir = data_dir / "entries"
        self.db = db
        self.dictionary = db.parent / "dictionary.json"
        self.ddl = REPO_ROOT / "schema" / "belisarius.sql"
        self.schema = REPO_ROOT / "schema" / "entry.schema.json"


def resolve_paths(args) -> Paths:
    data_dir = args.data_dir or os.environ.get("BELISARIUS_DATA_DIR") or str(REPO_ROOT / "data")
    data_dir = Path(data_dir).expanduser().resolve()
    db = args.db or os.environ.get("BELISARIUS_DB") or str(data_dir / "db" / "belisarius.sqlite")
    return Paths(data_dir, Path(db).expanduser().resolve())


def make_engine(p: Paths) -> tuple[SQLiteStorage, SearchEngine]:
    st = SQLiteStorage(p.db, p.ddl, p.dictionary)
    return st, SearchEngine(st)


def _emit(obj, as_json: bool, text: str) -> None:
    if as_json:
        print(json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=True))
    else:
        print(text)


def collect_valid(p: Paths) -> tuple[list[tuple[str, dict]], list[str]]:
    loaded, errs = validator.load_entries(p.entries_dir)
    records: list[tuple[str, dict]] = []
    seen: dict[str, str] = {}
    for path, e in loaded:
        rel = str(path.relative_to(p.data_dir))
        verrs = validator.validate_entry(e, rel)
        verrs += validator.check_layout(path, e, p.entries_dir)
        if isinstance(e, dict):
            eid = e.get("id")
            if isinstance(eid, str):
                if eid in seen:
                    verrs.append(f"{rel}: duplicate id '{eid}' (also {seen[eid]})")
                else:
                    seen[eid] = rel
        errs.extend(verrs)
        if not verrs and isinstance(e, dict):
            records.append((rel, e))
    return records, errs


def source_digest(p: Paths) -> str:
    return digest_sources(p.entries_dir, [p.ddl, *verbatim_files(p.data_dir), *failure_pattern_files(p.data_dir)])


def _rebuild(p: Paths) -> tuple[int, list[tuple[str, dict]]]:
    records, errs = collect_valid(p)
    if errs:
        for e in errs:
            print(f"error: {e}", file=sys.stderr)
        return 1, []
    st, _ = make_engine(p)
    st.build(records, source_digest(p), load_verbatim(p.data_dir), load_failure_patterns(p.data_dir))
    _sync_web_dictionary(p)
    return 0, records


def cmd_build(args, p: Paths) -> int:
    rc, records = _rebuild(p)
    if rc != 0:
        return rc
    _emit({"built": len(records), "db": str(p.db), "dictionary": str(p.dictionary)},
          args.json, f"build: ok entries={len(records)} db={p.db}")
    return 0


def _sync_web_dictionary(p: Paths) -> None:
    default_dict = (REPO_ROOT / "data" / "db" / "dictionary.json").resolve()
    web_dict = REPO_ROOT / "web" / "data" / "dictionary.json"
    if p.dictionary.resolve() == default_dict and web_dict.parent.is_dir() and p.dictionary.is_file():
        shutil.copyfile(p.dictionary, web_dict)


def _filters(args) -> dict:
    return dict(
        domain=getattr(args, "domain", None), lang=getattr(args, "lang", None),
        kind=getattr(args, "kind", None), prop=getattr(args, "prop", None),
        iface=getattr(args, "iface", None),
        license=getattr(args, "license", None),
        source_tier=getattr(args, "source_tier", None),
        status=getattr(args, "status", None),
    )


def cmd_search(args, p: Paths) -> int:
    _, eng = make_engine(p)
    res = eng.search(args.query, **_filters(args))
    _emit(res, args.json, "\n".join(eng.compact(e) for e in res) if res else "(no matches)")
    return 0


def cmd_list(args, p: Paths) -> int:
    _, eng = make_engine(p)
    res = eng.list(**_filters(args))
    _emit(res, args.json, "\n".join(eng.compact(e) for e in res) if res else "(no matches)")
    return 0


def cmd_get(args, p: Paths) -> int:
    _, eng = make_engine(p)
    e = eng.get(args.id)
    if e is None:
        print(f"error: id not found: {args.id}", file=sys.stderr)
        return 1
    _emit(e, args.json, eng.compact_full(e))
    return 0


def cmd_stats(args, p: Paths) -> int:
    _, eng = make_engine(p)
    s = eng.stats()
    lines = [f"total: {s['total']}"]
    for key in ("by_domain", "by_kind", "by_language", "by_iface", "by_prop"):
        lines.append(f"{key}: " + " ".join(f"{k}={v}" for k, v in s[key].items()))
    _emit(s, args.json, "\n".join(lines))
    return 0


def cmd_add(args, p: Paths) -> int:
    src = Path(args.path)
    try:
        e = json.loads(src.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as ex:
        print(f"error: cannot read {src}: {ex}", file=sys.stderr)
        return 1
    if isinstance(e, dict):
        e["status"] = "candidate"
    errs = validator.validate_entry(e, str(src))
    if errs:
        for x in errs:
            print(f"error: {x}", file=sys.stderr)
        return 1
    dest = p.entries_dir / e["domain"] / f"{e['id']}.json"
    for existing in p.entries_dir.rglob(f"{e['id']}.json") if p.entries_dir.is_dir() else []:
        if existing.resolve() != dest.resolve():
            print(f"error: duplicate id '{e['id']}' at {existing}", file=sys.stderr)
            return 1
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(e, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    rc = cmd_build(argparse.Namespace(json=args.json), p)
    if rc == 0 and not args.json:
        print(f"add: ok {dest.relative_to(p.data_dir)}")
    return rc


def cmd_check(args, p: Paths) -> int:
    records, errs = collect_valid(p)
    st, _ = make_engine(p)
    if not st.exists():
        errs.append(f"db missing: {p.db} (run: belisarius build)")
    else:
        try:
            meta = st.meta()
            if meta.get("source_digest") != source_digest(p):
                errs.append("db stale: source entries/DDL changed since last build")
            if meta.get("entry_count") != str(len(records)):
                errs.append(f"db entry_count={meta.get('entry_count')} != sources={len(records)}")
            ids_db = {r["id"] for r in st.query_sql("SELECT id FROM entries")[1] and
                      [{"id": x[0]} for x in st.query_sql("SELECT id FROM entries")[1]]}
            ids_src = {e["id"] for _, e in records}
            if ids_db != ids_src:
                errs.append("db ids != source ids")
            fts_n = st.query_sql("SELECT count(*) FROM entries_fts")[1][0][0]
            if fts_n != len(records):
                errs.append(f"fts rows={fts_n} != sources={len(records)}")
            verbatim = load_verbatim(p.data_dir)
            vrows = st.query_sql("SELECT id, source_path, body, sha256 FROM verbatim_records ORDER BY id")[1]
            if len(vrows) != len(verbatim):
                errs.append(f"verbatim rows={len(vrows)} != sources={len(verbatim)}")
            by_id = {row[0]: row for row in vrows}
            for vid, source_path, body, sha256 in verbatim:
                row = by_id.get(vid)
                if row is None:
                    errs.append(f"verbatim missing in db: {vid}")
                elif row[1] != source_path or row[2] != body or row[3] != sha256:
                    errs.append(f"verbatim mismatch: {vid}")
            patterns = load_failure_patterns(p.data_dir)
            frows = st.query_sql("SELECT model_slot, status, body, source_path, sha256 FROM failure_patterns ORDER BY model_slot")[1]
            if patterns and {row[0] for row in frows} != set(FAILURE_SLOTS):
                errs.append("failure_patterns slots != grok,claude,gpt,gemini,deepseek,other")
            if len(frows) != len(patterns):
                errs.append(f"failure_patterns rows={len(frows)} != sources={len(patterns)}")
            by_slot = {row[0]: row for row in frows}
            for slot, status, body, source_path, sha256 in patterns:
                row = by_slot.get(slot)
                if row is None:
                    errs.append(f"failure_patterns missing in db: {slot}")
                elif row[1] != status or row[2] != body or row[3] != source_path or row[4] != sha256:
                    errs.append(f"failure_patterns mismatch: {slot}")
        except StorageError as ex:
            errs.append(f"db error: {ex}")
        if not p.dictionary.is_file():
            errs.append(f"dictionary missing: {p.dictionary}")
        else:
            try:
                d = json.loads(p.dictionary.read_text(encoding="utf-8"))
                if d.get("source_digest") != source_digest(p):
                    errs.append("dictionary stale")
            except json.JSONDecodeError:
                errs.append("dictionary invalid JSON")
    url_results = []
    if args.verify_urls:
        url_results, uerrs = validator.verify_urls([(e["id"], e) for _, e in records])
        errs.extend(uerrs)
    out = {
        "ok": not errs,
        "entries": len(records),
        "errors": errs,
        "urls": [{"id": i, "url": u, "http": c} for i, u, c in url_results],
    }
    if args.json:
        print(json.dumps(out, indent=2, sort_keys=True))
    else:
        for i, u, c in url_results:
            print(f"url: {i} {u} HTTP {c}")
        for e in errs:
            print(f"error: {e}")
        print(f"check: {'ok' if not errs else 'fail'} entries={len(records)} errors={len(errs)}"
              + (f" urls_checked={len(url_results)}" if args.verify_urls else ""))
    return 0 if not errs else 1


def _failure_path(p: Paths, slot: str) -> Path:
    return p.data_dir / "failure_patterns" / f"{slot}.json"


def _actor_slot(args) -> str | None:
    actor = getattr(args, "actor", None) or os.environ.get("BELISARIUS_ACTOR_SLOT")
    if actor is None or actor == "":
        return None
    return actor


def cmd_failure_get(args, p: Paths) -> int:
    _, eng = make_engine(p)
    if getattr(args, "all", False):
        try:
            cols, rows = eng.sql(
                "SELECT model_slot, status, body, source_path, sha256 FROM failure_patterns ORDER BY model_slot"
            )
        except StorageError as ex:
            print(f"error: {ex}", file=sys.stderr)
            return 1
        recs = [dict(zip(cols, row)) for row in rows]
        _emit(recs, args.json, "\n".join(f"{r['model_slot']}: {r['status']}" for r in recs) if recs else "(no matches)")
        return 0
    if not args.slot or args.slot not in FAILURE_SLOTS:
        print("error: failure-get requires a model slot or --all", file=sys.stderr)
        return 1
    try:
        cols, rows = eng.sql(
            "SELECT model_slot, status, body, source_path, sha256 FROM failure_patterns "
            f"WHERE model_slot = '{args.slot}'"
        )
    except StorageError as ex:
        print(f"error: {ex}", file=sys.stderr)
        return 1
    if not rows:
        print(f"error: failure pattern not found: {args.slot}", file=sys.stderr)
        return 1
    rec = dict(zip(cols, rows[0]))
    _emit(rec, args.json, rec["body"] if rec["body"] else f"{args.slot}: {rec['status']}")
    return 0


def cmd_failure_append(args, p: Paths) -> int:
    if args.slot not in FAILURE_SLOTS:
        print(f"error: unknown model slot: {args.slot}", file=sys.stderr)
        return 1
    actor = _actor_slot(args)
    if actor is None:
        print("error: failure-append requires --actor <model_slot> or BELISARIUS_ACTOR_SLOT", file=sys.stderr)
        return 2
    if actor not in FAILURE_SLOTS:
        print(f"error: unknown actor slot: {actor}", file=sys.stderr)
        return 2
    if actor != args.slot:
        print(
            f"error: cross-model write forbidden: actor={actor} cannot modify slot={args.slot}",
            file=sys.stderr,
        )
        return 2
    path = _failure_path(p, args.slot)
    if not path.is_file():
        print(f"error: failure pattern file missing: {path}", file=sys.stderr)
        return 1
    addition = args.text if args.text is not None else sys.stdin.read()
    if addition == "":
        print("error: empty failure pattern append", file=sys.stderr)
        return 1
    doc = json.loads(path.read_text(encoding="utf-8"))
    body = doc.get("body") or ""
    doc["body"] = body + (("" if body.endswith("\n") or body == "" else "\n") + addition)
    if not doc["body"].endswith("\n"):
        doc["body"] += "\n"
    doc["status"] = "populated"
    doc["model_slot"] = args.slot
    path.write_text(json.dumps(doc, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    rc, _ = _rebuild(p)
    if rc != 0:
        return rc
    _emit({"model_slot": args.slot, "status": "populated", "appended": True}, args.json, f"failure-append: ok {args.slot}")
    return 0


def cmd_sql(args, p: Paths) -> int:
    _, eng = make_engine(p)
    try:
        cols, rows = eng.sql(args.statement)
    except ReadOnlyViolation as ex:
        print(f"error: {ex}", file=sys.stderr)
        return 3
    if args.json:
        print(json.dumps([dict(zip(cols, r)) for r in rows], indent=2, sort_keys=True, ensure_ascii=True))
    else:
        print(" | ".join(cols))
        for r in rows:
            print(" | ".join("" if v is None else str(v) for v in r))
    return 0



def _find_entry(p: Paths, eid: str) -> tuple[Path, dict] | tuple[None, None]:
    loaded, _ = validator.load_entries(p.entries_dir)
    for path, e in loaded:
        if isinstance(e, dict) and e.get("id") == eid:
            return path, e
    return None, None


def _suggested_status(current, passed: bool, *, direct_read: bool = False):
    result = next_status(current, "pass" if passed else "fail", direct_read=direct_read)
    if current == "candidate":
        return result["to"]
    return result


def _apply_target(suggested) -> str | None:
    if isinstance(suggested, dict):
        return suggested.get("to")
    return suggested


def cmd_verify(args, p: Paths) -> int:
    """Schema-check an entry, optionally run its probe, and stage a status change."""
    path, e = _find_entry(p, args.id)
    if path is None or e is None:
        print(f"error: id not found: {args.id}", file=sys.stderr)
        return 1
    rel = str(path.relative_to(p.data_dir))
    verrs = validator.validate_entry(e, rel)
    verrs += validator.check_layout(path, e, p.entries_dir)
    current = e.get("status")
    passed = False
    reason = "schema_invalid"
    probe_ok = False
    if not verrs:
        probe = e.get("probe")
        if probe is None:
            passed, reason = True, "schema_ok"
        else:
            passed, reason = validator.run_probe(probe)
            probe_ok = passed
    # Candidate promotion: schema_ok AND (probe_pass OR --direct-read).
    # A present failing probe cannot be overridden by --direct-read.
    promote_direct = bool(probe_ok or (e.get("probe") is None and getattr(args, "direct_read", False)))
    suggested = _suggested_status(current, passed, direct_read=promote_direct)
    applied = False
    if args.apply:
        target = _apply_target(suggested)
        if target is not None and target != current:
            e["status"] = target
            path.write_text(json.dumps(e, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
            applied = True
            build_rc, _ = _rebuild(p)
            if build_rc != 0:
                return build_rc
    result = {
        "id": args.id,
        "passed": passed,
        "reason": reason,
        "suggested_status": suggested,
        "from": current,
        "applied": applied,
        "errors": verrs,
    }
    text = (
        f"verify: {'pass' if passed else 'fail'} id={args.id} reason={reason} "
        f"suggested_status={suggested if not isinstance(suggested, dict) else suggested.get('to')} "
        f"applied={str(applied).lower()}"
    )
    if verrs and not args.json:
        for err in verrs:
            print(f"error: {err}", file=sys.stderr)
    _emit(result, args.json, text)
    return 0 if passed else 1


def cmd_status_transition(args, p: Paths) -> int:
    """Compute the next dictionary API-drift status. Does not rewrite entries."""
    current = args.status
    if args.id:
        records, errs = collect_valid(p)
        if errs:
            for e in errs:
                print(f"error: {e}", file=sys.stderr)
            return 1
        found = None
        for _, e in records:
            if e["id"] == args.id:
                found = e
                break
        if found is None:
            print(f"error: id not found: {args.id}", file=sys.stderr)
            return 1
        current = found.get("status")
    try:
        result = next_status(
            current,
            args.check,
            consecutive_failures=args.consecutive_failures,
            direct_read=args.direct_read,
            human_override=args.human_override,
            human_status=args.to,
        )
    except LifecycleError as ex:
        print(f"error: {ex}", file=sys.stderr)
        return 1
    result["id"] = args.id
    result["dictionary_status_meaning"] = (
        "dictionary API-drift status; separate from Archimedes workflow run health"
    )
    _emit(
        result,
        args.json,
        f"status-transition: {result['from']} -> {result['to']} ({result['reason']})",
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="machine-readable JSON output")

    ap = argparse.ArgumentParser(prog="belisarius", description="Project Belisarius dictionary CLI")
    ap.add_argument("--data-dir", help="data dir containing entries/ (env BELISARIUS_DATA_DIR)")
    ap.add_argument("--db", help="SQLite db path (env BELISARIUS_DB)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("build", parents=[common]); sp.set_defaults(fn=cmd_build)

    def add_filters(x):
        x.add_argument("--domain")
        x.add_argument("--lang")
        x.add_argument("--kind", choices=validator.KINDS)
        x.add_argument("--prop", choices=validator.PROPS)
        x.add_argument("--license")
        x.add_argument("--iface", choices=validator.IFACES)
        x.add_argument("--source-tier", choices=validator.SOURCE_TIERS)
        x.add_argument("--status", choices=validator.STATUSES)

    sp = sub.add_parser("search", parents=[common]); sp.add_argument("query"); add_filters(sp); sp.set_defaults(fn=cmd_search)
    sp = sub.add_parser("list", parents=[common]); add_filters(sp); sp.set_defaults(fn=cmd_list)
    sp = sub.add_parser("get", parents=[common]); sp.add_argument("id"); sp.set_defaults(fn=cmd_get)
    sp = sub.add_parser("stats", parents=[common]); sp.set_defaults(fn=cmd_stats)
    sp = sub.add_parser("add", parents=[common]); sp.add_argument("path"); sp.set_defaults(fn=cmd_add)
    sp = sub.add_parser("check", parents=[common]); sp.add_argument("--verify-urls", action="store_true"); sp.set_defaults(fn=cmd_check)
    sp = sub.add_parser("verify", parents=[common], help="schema-check an entry and run its optional probe (dry-run unless --apply)")
    sp.add_argument("id")
    sp.add_argument("--apply", action="store_true", help="write suggested status back to the entry JSON")
    sp.add_argument("--direct-read", action="store_true", help="allow candidate promotion after schema_ok when no probe is present")
    sp.set_defaults(fn=cmd_verify)
    sp = sub.add_parser("sql", parents=[common]); sp.add_argument("statement"); sp.set_defaults(fn=cmd_sql)
    sp = sub.add_parser("failure-get", parents=[common], help="read one or all model-slot failure patterns from SQLite")
    sp.add_argument("slot", nargs="?", choices=list(FAILURE_SLOTS))
    sp.add_argument("--all", action="store_true", help="read all six model-slot forms")
    sp.set_defaults(fn=cmd_failure_get)
    sp = sub.add_parser("failure-append", parents=[common], help="append verbatim text to the actor's own model-slot form and rebuild")
    sp.add_argument("slot", choices=list(FAILURE_SLOTS))
    sp.add_argument("--actor", choices=list(FAILURE_SLOTS), help="acting model slot; or set BELISARIUS_ACTOR_SLOT")
    sp.add_argument("--text", help="verbatim failure/fork pattern; reads stdin when omitted")
    sp.set_defaults(fn=cmd_failure_append)

    def add_transition(name, help_text):
        sp = sub.add_parser(name, parents=[common], help=help_text)
        sp.add_argument("--id", help="read current dictionary status from this entry id")
        sp.add_argument("--status", choices=validator.STATUSES, help="current dictionary status if --id is omitted")
        sp.add_argument("--check", choices=["pass", "fail"], required=True)
        sp.add_argument("--consecutive-failures", type=int, default=None)
        sp.add_argument("--direct-read", action="store_true")
        sp.add_argument("--human-override", action="store_true")
        sp.add_argument("--to", choices=validator.STATUSES, default=None)
        sp.set_defaults(fn=cmd_status_transition)

    add_transition("status-transition", "compute next dictionary API-drift status (no entry rewrite)")
    add_transition("audit-status", "alias of status-transition")
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    p = resolve_paths(args)
    try:
        return args.fn(args, p)
    except StorageError as ex:
        print(f"error: {ex}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
