# Quick Start (Cursor Plugin)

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
