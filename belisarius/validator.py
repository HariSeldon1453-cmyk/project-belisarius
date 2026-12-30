"""Validation: schema contract, semi-formal no-prose enforcement, iface vocabulary,
optional repo_url liveness."""

from __future__ import annotations

import json
from datetime import date
import os
import re
import subprocess
from pathlib import Path

PROPS = [
    "ct", "!ct", "ct_partial", "det", "rand", "exact", "approx", "no_alloc",
    "in_place", "simd", "parallel", "no_std", "cli", "lib", "vectors",
]
KINDS = ["external_library", "external_tool", "dataset_vectors"]
IFACES = ["c_abi", "cpp_lib", "rust_crate", "python_pkg", "cli_pipe", "smtlib2", "json_vectors"]
VISIBILITY = ["public", "private"]
REQUIRED = [
    "id", "name", "kind", "domain", "languages", "license", "visibility",
    "spec", "entry", "build_or_install", "tags", "last_verified",
    "iface", "repo_url",
]
OPTIONAL = ["symbols", "refs", "core_path", "core_symbol", "source_tier",
            "status", "version_pin", "license_checked_at", "role", "io_contract", "verified_by",
            "probe"]
PROBE_KEYS = ("cmd", "input", "expect", "timeout_s")
PROBE_TIMEOUT_DEFAULT = 10
PROBE_TIMEOUT_MAX = 60
# Dictionary API-drift status: does the pinned upstream API/license/symbol still match source?
# Strictly separate from Archimedes workflow run health.
STATUSES = ["candidate", "verified", "degraded", "quarantined", "rejected"]
VERIFIED_BY = ["direct_read", "agent_relay"]
SOURCE_TIERS = ["tier1_canonical", "tier2_ecosystem", "tier3_specialized"]
FORBIDDEN_KEYS = {"summary", "description", "desc", "prose", "overview", "notes", "about"}
SPEC_REQUIRED = ["op", "in", "out", "cost", "props"]
SPEC_MAX = {"op": 160, "in": 160, "out": 160, "cost": 120}

ID_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
DOMAIN_RE = re.compile(r"^[a-z][a-z0-9_]*$")
DATE_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
SYMBOL_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
CORE_PATH_RE = re.compile('^(?!/)(?!.*(?:^|/)\\.\\.?(?:/|$))[^\\s\\\\]+$')
CORE_SYMBOL_RE = re.compile('^[A-Za-z_][A-Za-z0-9_]*(?:(?:::|\\.)[A-Za-z_][A-Za-z0-9_]*)*(?:,\\s*[A-Za-z_][A-Za-z0-9_]*(?:(?:::|\\.)[A-Za-z_][A-Za-z0-9_]*)*)*$')


def _is_str(v) -> bool:
    return isinstance(v, str) and len(v) > 0


def _is_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _find_forbidden(obj, path="$") -> list[str]:
    hits = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k.lower() in FORBIDDEN_KEYS:
                hits.append(f"{path}.{k}")
            hits.extend(_find_forbidden(v, f"{path}.{k}"))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            hits.extend(_find_forbidden(v, f"{path}[{i}]"))
    return hits


def validate_entry(e, source: str = "<entry>") -> list[str]:
    errs: list[str] = []
    p = source
    if not isinstance(e, dict):
        return [f"{p}: entry must be a JSON object"]

    for hit in _find_forbidden(e):
        errs.append(f"{p}: prose field forbidden: {hit}")

    for k in REQUIRED:
        if k not in e:
            errs.append(f"{p}: missing required field '{k}'")
    for k in e:
        if k not in REQUIRED and k not in OPTIONAL:
            errs.append(f"{p}: unknown field '{k}'")

    if "id" in e and not (isinstance(e["id"], str) and ID_RE.match(e["id"]) and len(e["id"]) <= 64):
        errs.append(f"{p}: invalid id (pattern {ID_RE.pattern})")
    if "name" in e and not (_is_str(e["name"]) and len(e["name"]) <= 80):
        errs.append(f"{p}: invalid name")
    kind = e.get("kind")
    if "kind" in e and kind not in KINDS:
        errs.append(f"{p}: invalid kind '{kind}'")
    if "domain" in e and not (isinstance(e["domain"], str) and DOMAIN_RE.match(e["domain"])):
        errs.append(f"{p}: invalid domain slug")
    if "languages" in e:
        langs = e["languages"]
        if not (isinstance(langs, list) and langs and all(_is_str(x) for x in langs)):
            errs.append(f"{p}: languages must be a non-empty string array")
        elif len(set(langs)) != len(langs):
            errs.append(f"{p}: duplicate languages")
    if "license" in e and not _is_str(e["license"]):
        errs.append(f"{p}: invalid license")
    if "visibility" in e and e["visibility"] not in VISIBILITY:
        errs.append(f"{p}: invalid visibility")
    if "build_or_install" in e and not _is_str(e["build_or_install"]):
        errs.append(f"{p}: invalid build_or_install")
    if "tags" in e:
        tags = e["tags"]
        if not (isinstance(tags, list) and all(_is_str(x) for x in tags)):
            errs.append(f"{p}: tags must be a string array")
        elif len(set(tags)) != len(tags):
            errs.append(f"{p}: duplicate tags")
    if "last_verified" in e and not (isinstance(e["last_verified"], str) and DATE_RE.match(e["last_verified"])):
        errs.append(f"{p}: last_verified must be YYYY-MM-DD")
    if "repo_url" in e and not (isinstance(e["repo_url"], str) and e["repo_url"].startswith("https://")):
        errs.append(f"{p}: repo_url must start with https://")
    for arr, rx in (("symbols", SYMBOL_RE), ("refs", None)):
        if arr in e:
            v = e[arr]
            if not (isinstance(v, list) and all(_is_str(x) for x in v)):
                errs.append(f"{p}: {arr} must be a string array")
            elif len(set(v)) != len(v):
                errs.append(f"{p}: duplicate {arr}")
            elif rx and any(not rx.match(x) for x in v):
                errs.append(f"{p}: invalid identifier in {arr}")

    for k, rx in (("core_path", CORE_PATH_RE), ("core_symbol", CORE_SYMBOL_RE)):
        if k in e and not (_is_str(e[k]) and rx.fullmatch(e[k])):
            errs.append(f"{p}: invalid {k}")
    if "source_tier" in e and e["source_tier"] not in SOURCE_TIERS:
        errs.append(f"{p}: invalid source_tier '{e['source_tier']}'")

    for k, allowed in (("status", STATUSES), ("verified_by", VERIFIED_BY)):
        if k in e and e[k] not in allowed:
            errs.append(f"{p}: invalid {k} '{e[k]}'")
    patterns = {
        "version_pin": (r"\S+", None),
        "role": (r"[a-z][a-z0-9_.-]*(?:, [a-z][a-z0-9_.-]*)*", 160),
        "io_contract": (r"[^\r\n]+ -> [^\r\n]+", 240),
    }
    for k, (pattern, mx) in patterns.items():
        if k in e:
            v = e[k]
            if not (_is_str(v) and re.fullmatch(pattern, v) and (mx is None or len(v) <= mx)):
                errs.append(f"{p}: invalid {k}")
    if "license_checked_at" in e:
        v = e["license_checked_at"]
        valid = isinstance(v, str) and DATE_RE.fullmatch(v)
        if valid:
            try:
                date.fromisoformat(v)
            except ValueError:
                valid = False
        if not valid:
            errs.append(f"{p}: license_checked_at must be YYYY-MM-DD")

    spec = e.get("spec")
    if "spec" in e:
        if not isinstance(spec, dict):
            errs.append(f"{p}: spec must be an object")
        else:
            for k in SPEC_REQUIRED:
                if k not in spec:
                    errs.append(f"{p}: spec missing '{k}'")
            for k in spec:
                if k not in SPEC_REQUIRED:
                    errs.append(f"{p}: unknown spec field '{k}'")
            for k, mx in SPEC_MAX.items():
                if k in spec:
                    if not _is_str(spec[k]):
                        errs.append(f"{p}: spec.{k} must be a non-empty string")
                    elif len(spec[k]) > mx:
                        errs.append(f"{p}: spec.{k} length {len(spec[k])} > {mx}")
                    elif "\n" in spec[k]:
                        errs.append(f"{p}: spec.{k} must be single-line")
            if "props" in spec:
                props = spec["props"]
                if not isinstance(props, list):
                    errs.append(f"{p}: spec.props must be an array")
                else:
                    for pr in props:
                        if pr not in PROPS:
                            errs.append(f"{p}: spec.props unknown flag '{pr}'")
                    if len(set(map(str, props))) != len(props):
                        errs.append(f"{p}: spec.props duplicate flag")

    ent = e.get("entry")
    if "entry" in e:
        if not isinstance(ent, dict):
            errs.append(f"{p}: entry must be an object")
        else:
            for k in ent:
                if k not in ("header", "symbol", "binary", "cmd"):
                    errs.append(f"{p}: unknown entry field '{k}'")
                elif not _is_str(ent[k]):
                    errs.append(f"{p}: entry.{k} must be a non-empty string")
            if kind == "external_library":
                for k in ("header", "symbol"):
                    if k not in ent:
                        errs.append(f"{p}: entry.{k} required for kind={kind}")
            if kind in ("external_tool", "dataset_vectors"):
                for k in ("binary", "cmd"):
                    if k not in ent:
                        errs.append(f"{p}: entry.{k} required for kind=external_tool")

    if "iface" in e:
        iv = e["iface"]
        if not (isinstance(iv, list) and iv):
            errs.append(f"{p}: iface must be a non-empty array")
        else:
            for x in iv:
                if x not in IFACES:
                    errs.append(f"{p}: iface unknown value '{x}'")
            if len(set(map(str, iv))) != len(iv):
                errs.append(f"{p}: iface duplicate value")

    if "probe" in e:
        errs.extend(_validate_probe(e["probe"], p))
    return errs


def _validate_probe(probe, p: str) -> list[str]:
    errs: list[str] = []
    if not isinstance(probe, dict):
        return [f"{p}: probe must be an object"]
    for k in probe:
        if k not in PROBE_KEYS:
            errs.append(f"{p}: unknown probe field '{k}'")
    if "cmd" not in probe:
        errs.append(f"{p}: probe missing 'cmd'")
    else:
        cmd = probe["cmd"]
        if not (isinstance(cmd, list) and cmd and all(_is_str(x) for x in cmd)):
            errs.append(f"{p}: probe.cmd must be a non-empty argv string array")
    for k in ("input", "expect"):
        if k in probe and not isinstance(probe[k], str):
            errs.append(f"{p}: probe.{k} must be a string")
    if "timeout_s" in probe:
        t = probe["timeout_s"]
        if not (_is_number(t) and 0 < t <= PROBE_TIMEOUT_MAX):
            errs.append(f"{p}: probe.timeout_s must be a number in (0, {PROBE_TIMEOUT_MAX}]")
    return errs


def run_probe(probe: dict) -> tuple[bool, str]:
    """Execute probe.cmd with shell=False. Returns (passed, reason)."""
    timeout = probe.get("timeout_s", PROBE_TIMEOUT_DEFAULT)
    kwargs = {
        "shell": False,
        "timeout": timeout,
        "capture_output": True,
        "text": True,
    }
    if "input" in probe:
        kwargs["input"] = probe["input"]
    try:
        r = subprocess.run(probe["cmd"], **kwargs)
    except subprocess.TimeoutExpired:
        return False, "probe_timeout"
    except OSError as ex:
        return False, f"probe_exec_error:{ex.__class__.__name__}"
    if r.returncode != 0:
        return False, f"probe_exit_{r.returncode}"
    expect = probe.get("expect")
    if expect is not None and expect not in (r.stdout or ""):
        return False, "probe_expect_mismatch"
    return True, "probe_ok"


def load_entries(entries_dir: Path) -> tuple[list[tuple[Path, dict]], list[str]]:
    loaded: list[tuple[Path, dict]] = []
    errs: list[str] = []
    if not entries_dir.is_dir():
        return loaded, [f"entries dir not found: {entries_dir}"]
    for path in sorted(entries_dir.rglob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as ex:
            errs.append(f"{path}: invalid JSON: {ex}")
            continue
        loaded.append((path, data))
    return loaded, errs


def check_layout(path: Path, e: dict, entries_dir: Path) -> list[str]:
    errs = []
    rel = path.relative_to(entries_dir)
    if isinstance(e, dict) and isinstance(e.get("id"), str) and path.stem != e["id"]:
        errs.append(f"{rel}: filename != id '{e['id']}'")
    if isinstance(e, dict) and isinstance(e.get("domain"), str) and len(rel.parts) >= 2 and rel.parts[0] != e["domain"]:
        errs.append(f"{rel}: directory != domain '{e['domain']}'")
    return errs


def url_status(url: str, timeout: int = 30) -> str:
    try:
        r = subprocess.run(
            ["curl", "-sIL", "-o", os.devnull, "-w", "%{http_code}", "--max-time", str(timeout), url],
            capture_output=True, text=True, timeout=timeout + 5,
        )
        return r.stdout.strip() or "000"
    except (OSError, subprocess.TimeoutExpired):
        return "000"


def verify_urls(entries: list[tuple[str, dict]]) -> tuple[list[tuple[str, str, str]], list[str]]:
    results = []
    errs = []
    for eid, e in entries:
        url = e.get("repo_url")
        if not url or e.get("visibility") != "public":
            continue
        code = url_status(url)
        results.append((eid, url, code))
        if code != "200":
            errs.append(f"{eid}: repo_url {url} -> HTTP {code}")
    return results, errs
