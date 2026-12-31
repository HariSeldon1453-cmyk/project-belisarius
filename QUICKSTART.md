# Quick Start (Cursor Plugin)

Algorithm core: [ALGORITHM_CORE.md](ALGORITHM_CORE.md).

## Copy-Paste Starter Prompt

```text
Before writing custom code for a standard algorithm, solver, parser, or CLI tool, search Project Belisarius first (`./bin/belisarius search "<query>"` or read `data/db/dictionary.json`). Reuse an existing entry when its `iface` and `spec` fit, and run `./bin/belisarius verify <id>` before trusting a `candidate` entry.
Keep stored entries compact. When you report a match to the owner, restate the chosen `id`, what it does, inputs, outputs, and install command in plain English. Do not paste the mathematical `spec` unless the owner asks for the compact form.
Before the task, read any failure-pattern slot with `./bin/belisarius failure-get <slot> --json` or all slots with `./bin/belisarius failure-get --all --json`. On failure or divergence, append only to your own slot: `./bin/belisarius failure-append <slot> --actor <slot> --text '...'` (or set `BELISARIUS_ACTOR_SLOT`). Cross-model writes are rejected.
```

![HiGHS entry tokens from data/entries/optimization/highs.json](assets/notation-map.svg)

Contract: reads may use compact CLI output or mixed English/JSON. Writes must be strict entry JSON accepted by `belisarius add` / `belisarius build`. JSON files under `data/entries/` are the source of truth. Built to run across Grok, Claude, and GPT agents for token-efficient cross-model collaboration.

Owner readout: compact `spec` math stays in the catalog. The AI must explain the same facts to the owner in plain English so the owner can decide without reading the notation.

1. Install the `belisarius` plugin in Cursor, or clone `https://github.com/HariSeldon1453-cmyk/project-belisarius`.
2. Build the local SQLite index with `./bin/belisarius build` (or set `BELISARIUS_DB` / `BELISARIUS_DATA_DIR` to your checkout).
3. Ask Cursor Agent to search for composable open-source building blocks, or run `/verify-entry` and `/sync-feedback`. Browse the live explorer at https://belisarius.apps.grok.bot.

## Safety & Transparency

The compact symbolic notation in this repository is static metadata: structured I/O contracts and specs for AI indexing. It is not obfuscated or malicious code. The CLI is readable Python 3 stdlib with zero third-party dependencies. `belisarius verify` runs probes with `shell=False`, strict timeouts, and dry-run by default. `--apply` writes the entry JSON and rebuilds the compiled index.

## Notation Reference & Glossary

| Symbol | Meaning |
| --- | --- |
| `:=` | Definition: left-hand name is defined as the right-hand form. |
| `spec` | Compact contract: `op` (transform), `in`, `out`, `cost`, `props`. |
| `iface` | Composition ports listed below. |
| `c_abi` | C ABI / C headers, linkable from C and via FFI. |
| `cpp_lib` | C++ library API. |
| `rust_crate` | Rust crate API. |
| `python_pkg` | Python package bindings. |
| `cli_pipe` | Command-line, stdin/stdout pipe composable. |
| `smtlib2` | SMT-LIB2 input format. |
| `json_vectors` | JSON test-vector files. |
| `ct` | Constant-time. |
| `!ct` | Not constant-time. |
| `ct_partial` | Constant-time on a subset of inputs or paths. |
| `det` | Deterministic result for the same inputs. |
| `rand` | Randomized. |
| `exact` | Exact result. |
| `approx` | Approximate result. |
| `no_alloc` | No heap allocation. |
| `in_place` | In-place update. |
| `simd` | SIMD implementation available. |
| `parallel` | Parallel implementation available. |
| `no_std` | Freestanding / no standard library. |
| `cli` | Command-line interface. |
| `lib` | Library interface. |
| `vectors` | Test vectors available. |
| `status` | Dictionary lifecycle: `candidate`, `verified`, `degraded`, `quarantined`, `rejected`. |
| `probe` | Optional argv check (`cmd`, optional `input` / `expect` / `timeout_s`) run by `belisarius verify`. |
| `E_FAIL` | Runtime failure: apply a dictionary `status-transition`. |
| `E_GAP` | Missing coverage: count only; do not change dictionary status. |
| `E_ENV` | Environment/setup issue: ignore for dictionary status. |

## Language Transition Bridge

Read top to bottom. Each step keeps the same facts.

1. **Stage 0 — Plain English.** Human and AI prose.
2. **Stage 1 — Structured JSON.** Same facts in named fields. Writes must match `schema/entry.schema.json`.
3. **Stage 2 — CLI compact output.** Read-first rendering emitted by `belisarius get`.

Same real entry, `data/entries/optimization/highs.json`:

**1. Plain English**
```text
HiGHS is an MIT C/C++ solver for LP, MIP, and QP.
Call it as a C++ library, C ABI, Python package, or CLI.
It returns a status, solution vector, objective, and duals.
```

**2. Structured JSON**
```json
{"id":"highs","kind":"external_library","iface":["cpp_lib","c_abi","python_pkg","cli_pipe"],
 "spec":{"op":"min c^T x s.t. l<=Ax<=u, x_I in Z (LP|MIP|QP)","props":["det","approx","lib","cli","parallel"]},
 "entry":{"header":"Highs.h","symbol":"Highs::run"},"license":"MIT"}
```

**3. CLI compact output (`belisarius get highs`)**
```text
id: highs
name: HiGHS
kind: external_library
domain: optimization
languages: C++,C
iface: cpp_lib,c_abi,python_pkg,cli_pipe
license: MIT
visibility: public
spec.op: min c^T x s.t. l<=Ax<=u, x_I in Z (LP|MIP|QP)
spec.in: c:f64[n], A:sparse, l,u:f64[m], bounds:f64[n], integrality
spec.out: status, x*:f64[n], obj:f64, duals
spec.cost: LP: simplex/IPM poly T (avg); MIP: exp T (B&B)
spec.props: [det,approx,lib,cli,parallel]
entry: header=Highs.h symbol=Highs::run
build_or_install: cmake -S . -B build && cmake --build build | pip install highspy
tags: lp,mip,qp,linear-programming,mixed-integer,simplex,solver,optimization
last_verified: 2026-12-29
repo_url: https://github.com/ERGO-Code/HiGHS
status: verified
```
