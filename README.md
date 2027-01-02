# Project Belisarius

[support grok5] **Built for GPT, Claude, and Grok**

Project Belisarius is a compact semi-language dictionary of open-source libraries and tools. It is a plain SQLite + FTS5 CLI plus one skill file. GPT, Claude, and Grok can all search it. Highly compatible with Grok 5, enabling rapid resolution of complex engineering problems.

This repository currently holds 45 verified entries. The live catalog is at https://belisarius.apps.grok.bot.

## 3 core uses

1. **Cut frontier-model token cost.** Cheap models convert open-source repos into compact semi-language specs (I/O, interface, license, install). GPT, Claude, or Grok reads the short spec.
2. **Fast first-pass paper screening.** Turn claimed algorithms into formal I/O specs and runnable probes. Entries that fail or lack reproducible checks stay `candidate` or get `quarantined`. This is a fast pre-screen, not a final verdict.
3. **Closed-loop training for specialist AIs.** Every entry moves through `candidate -> verified / degraded / quarantined / rejected` based on deterministic probe results, giving task-specific models status feedback from checks.

## 4-step workflow

1. A cheap AI reads a repo or paper and writes a `candidate` semi-language entry.
2. A local probe runs with `./bin/belisarius verify <id>`. A pass can promote the entry to `verified`. Failures can flag `degraded` or `quarantined`. `./bin/belisarius check` confirms the compiled catalog matches the source files.
3. GPT, Claude, or Grok runs `./bin/belisarius search <query> --json`.
4. The frontier AI composes from verified building blocks and explains the pick in plain language.

New entries stay `candidate` until verify passes. `belisarius sql` is read-only.

## Examples

These examples use entries and commands that exist in this repository. They describe the intended workflow. They are not a recorded benchmark.

### Code reuse

A cheap AI distills `tiktoken` or `httpx` into a compact semi-language card. GPT, Claude, or Grok searches `tokenize` or `http`, reads the contract and install command, and integrates that library from the card.

```text
./bin/belisarius search tokenize --json
./bin/belisarius get tiktoken --json
./bin/belisarius search http --json
./bin/belisarius get httpx --json
```

`tiktoken` installs with `pip install tiktoken`. `httpx` installs with `pip install httpx`. Search `http` also returns `curl` and `reqwest`; pick the entry whose interface matches the task.

### Paper pre-screen

A cheap AI extracts a paper's claimed solver I/O and test vectors into a `candidate` entry. A local probe tests known inputs. `z3` has a recorded probe. `wycheproof` stores JSON test vectors. A mismatch stays visible before a human or frontier model spends hours auditing the paper. This is a pre-screen, not a final verdict.

```text
./bin/belisarius verify z3 --json
./bin/belisarius get wycheproof --json
```

## Measured compression benchmarks

Tokenized with `tiktoken 0.14.0` (`cl100k_base`); PDFs extracted with `pdftotext -enc UTF-8`; HTML stripped to body text.

| Source | License | Tokens | Ratio | Entry |
| --- | --- | --- | --- | --- |
| [SQLite Architecture](https://www.sqlite.org/arch.html) | Public domain | 1,811 → 353 tokens | **5.13×** | `sqlite-arch` (`verified`) |
| [NIST FIPS 180-4 (SHA-1/SHA-2)](https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.180-4.pdf) | US Gov public domain | 15,519 → 504 tokens | **30.79×** | `fips-180-4` (`verified`) |
| [NIST FIPS 197 (AES)](https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.197-upd1.pdf) | US Gov public domain | 26,327 → 536 tokens | **49.12×** | `fips-197` (`verified`) |

A failing candidate probe suggests `rejected`; failing checks on a verified entry transition `verified -> degraded -> quarantined`.

## Limits

- The catalog stores compact contracts. Full API detail still lives in the upstream project.
- An entry is trusted for reuse after it is `verified`. A `candidate` still needs `belisarius verify`.
- `belisarius check` validates the catalog files and compiled index. Probes run through `belisarius verify`.
- Probe commands need the named package or binary installed in the local environment.
- Search covers the entries in this repository. A missing result means the catalog has no matching entry yet.
- Status feedback and per-model failure-pattern slots are the training loop in this repo. There is no separate model trainer.

## Entry grammar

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
.cursor/skills/ .agents/skills/  # discoverable belisarius-dictionary skill
LICENSE                      # MIT
```

## Skills

- [`belisarius-dictionary`](skills/belisarius-dictionary/SKILL.md): Search, stage, and verify dictionary entries.
- [`grok5-tier-constraint`](skills/grok5-tier-constraint/SKILL.md): `[only grok5]` exclusive mandatory constraint. Grok 5 audits each module using Shannon entropy, marginal information gain, and Bayesian posterior updating, and must halt and notify the user before executing any module that standard Grok can handle.

## Test

```text
python3 -m unittest discover -s tests -v
./bin/belisarius build && ./bin/belisarius check --verify-urls
```
