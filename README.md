# Project Belisarius

## Quick Start (Cursor Plugin)

1. Install the `belisarius` plugin in Cursor, or clone `https://github.com/HariSeldon1453-cmyk/project-belisarius`.
2. Build the local SQLite index with `./bin/belisarius build` (or set `BELISARIUS_DB` / `BELISARIUS_DATA_DIR` to your checkout).
3. Ask Cursor Agent to search for composable open-source building blocks, or run `/verify-entry` and `/sync-feedback`. Browse the live explorer at https://belisarius.apps.grok.bot.

## Safety & Transparency

The compact symbolic / zero-prose notation ("semi-language") in this repository is plain static metadata: structured I/O contracts and specs for token-efficient AI indexing. It is not obfuscated or malicious code. The entire CLI is readable Python 3 stdlib with zero third-party dependencies. `belisarius verify` runs probes with `shell=False`, strict timeouts, and dry-run by default, writing only when `--apply` is passed.

## Notation Reference & Glossary

| Symbol | Meaning |
| --- | --- |
| `:=` | Definition: left-hand name is defined as the right-hand form. |
| `spec` | Compact contract: `op` (transform), `in`, `out`, `cost`, `props`. |
| `iface` | Composition ports: `c_abi`, `cpp_lib`, `rust_crate`, `python_pkg`, `cli_pipe`, `smtlib2`, `json_vectors`. |
| `ct` / `!ct` | Constant-time, or not constant-time. |
| `det` | Deterministic result for the same inputs. |
| `no_alloc` | No heap allocation. |
| `no_std` | Usable without the Rust standard library / freestanding. |
| `status` | Dictionary lifecycle: `candidate`, `verified`, `degraded`, `quarantined`, `rejected`. |
| `probe` | Optional argv check (`cmd`, optional `input` / `expect` / `timeout_s`) run by `belisarius verify`. |
| `E_FAIL` | Runtime failure: apply a dictionary `status-transition`. |
| `E_GAP` | Missing coverage: count only; do not change dictionary status. |
| `E_ENV` | Environment/setup issue: ignore for dictionary status. |

```text
belisarius := composable open-source building-block dictionary
resource   := external_library | external_tool | dataset_vectors
source     := data/entries/<domain>/<id>.json        (pure data)
storage    := data/db/belisarius.sqlite + data/db/dictionary.json   (compiled)
contract   := schema/entry.schema.json + schema/belisarius.sql
engine     := belisarius/storage.py (StorageBackend, SQLiteStorage)
              belisarius/validator.py (schema, no-prose, iface, urls)
              belisarius/search.py (SearchEngine(storage))
              belisarius/cli.py + bin/belisarius (thin CLI)
paths      := --data-dir | BELISARIUS_DATA_DIR ; --db | BELISARIUS_DB
```

## Entry grammar

```text
entry   := {id, name, kind, domain, languages[], iface[], license, visibility,
            spec, entry, build_or_install, tags[], last_verified, repo_url,
            symbols[]?, refs[]?, core_path?, core_symbol?, source_tier?,
            status?, version_pin?, license_checked_at?, role?, io_contract?, verified_by?,
            probe?}
probe   := {cmd: string[], input?: string, expect?: string, timeout_s?: number}
           # argv only (no shell); timeout_s default 10, max 60
status  := candidate | verified | degraded | quarantined | rejected
           # dictionary API-drift status; separate from Archimedes run health
verified_by := direct_read | agent_relay
source_tier := tier1_canonical | tier2_ecosystem | tier3_specialized
kind    := external_library | external_tool | dataset_vectors
spec    := {op, in, out, cost, props[]}
op      := symbolic transform, len <= 160, e.g. "min c^T x s.t. l<=Ax<=u, x_I in Z (LP|MIP|QP)"
entry   := {header, symbol}            (external_library)
         | {binary, cmd}               (external_tool | dataset_vectors)
forbid  := summary | description | desc | prose | overview | notes | about
```

## iface (composition ports)

```text
c_abi        := C ABI / headers, FFI-linkable
cpp_lib      := C++ library API
rust_crate   := Rust crate API
python_pkg   := Python package bindings
cli_pipe     := CLI, stdin/stdout pipe
smtlib2      := SMT-LIB2 input
json_vectors := JSON test vectors
```

## props

```text
ct | !ct | ct_partial | det | rand | exact | approx | no_alloc | in_place
simd | parallel | no_std | cli | lib | vectors
```

## CLI

```text
belisarius build
belisarius search <query> [--domain D] [--lang L] [--kind K] [--iface I] [--prop P] [--license LIC] [--source-tier T] [--status S] [--json]
belisarius list [--domain D] [--lang L] [--kind K] [--iface I] [--prop P] [--license LIC] [--json]
belisarius get <id> [--json]
belisarius stats [--json]
belisarius add <entry.json>
belisarius check [--verify-urls] [--json]
belisarius verify <id> [--apply] [--json]   # dry-run; --apply writes suggested status
belisarius status-transition --status S --check pass|fail [--consecutive-failures N] [--direct-read] [--human-override --to S] [--json]
belisarius audit-status ...   (alias of status-transition; does not rewrite entries)
belisarius sql "<SELECT|WITH ...>" [--json]      (mode=ro + PRAGMA query_only; mutations rejected)
```

## DB

```text
schema/belisarius.sql := entries, entry_languages, entry_iface, entry_props, entry_tags,
                         entry_symbols, entries_fts (FTS5), indexes
```

## Plugin

```text
.cursor-plugin/plugin.json   # Cursor / Grok Build plugin manifest (name: belisarius)
rules/ commands/ skills/     # cybernetic-loop rules, /verify-entry, /sync-feedback, dictionary skill
LICENSE                      # MIT
```

## Test

```text
python3 -m unittest discover -s tests -v
./bin/belisarius build && ./bin/belisarius check --verify-urls
```
