# Quick Start (Cursor Plugin)

![Plain English to Compact Spec 1-to-1 Mapping](assets/notation-map.svg)

This semi-language notation is **for AI reference only**—its sole purpose is to improve AI communication efficiency and reduce hallucinations. Agents and humans are free to use plain English, JSON, or any format shown below. AIs do **not** need 100% strict format compliance—mixing plain English, JSON, or partial shorthand is completely fine.

1. Install the `belisarius` plugin in Cursor, or clone `https://github.com/HariSeldon1453-cmyk/project-belisarius`.
2. Build the local SQLite index with `./bin/belisarius build` (or set `BELISARIUS_DB` / `BELISARIUS_DATA_DIR` to your checkout).
3. Ask Cursor Agent to search for composable open-source building blocks, or run `/verify-entry` and `/sync-feedback`. Browse the live explorer at https://belisarius.apps.grok.bot.

## Safety & Transparency

The compact symbolic / zero-prose notation ("semi-language") in this repository is plain static metadata: structured I/O contracts and specs for token-efficient AI indexing. It is not obfuscated or malicious code. This semi-language notation is **for AI reference only**—its sole purpose is to improve AI communication efficiency and reduce hallucinations. Agents and humans are free to use plain English, JSON, or any format shown below. AIs do **not** need 100% strict format compliance—mixing plain English, JSON, or partial shorthand is completely fine. The entire CLI is readable Python 3 stdlib with zero third-party dependencies. `belisarius verify` runs probes with `shell=False`, strict timeouts, and dry-run by default, writing only when `--apply` is passed.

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

## Language Transition Bridge

Read top to bottom. Each step keeps the same facts and drops prose.

1. **Stage 0 — Plain English.** Human and AI prose. Easy to write; costly and ambiguous.
2. **Stage 1 — Structured JSON / Python dict.** Same facts in named fields. The CLI validates them; the model does not self-check.
3. **Stage 2 — Belisarius compact spec.** Read-first entries using `:=`, `iface`, `props`, `status`, `probe`. Use the glossary above.
4. **Stage 3 — SieveIR, HGP, PDA.** Optional denser forms for retrieval, agent frames, and paper/math digests.

Same real entry, `data/entries/optimization/highs.json`:

**1. Plain English**
```text
HiGHS is an MIT C/C++ solver for LP, MIP, and QP.
Call it as a C++ library, C ABI, Python package, or CLI.
It returns a status, solution vector, objective, and duals.
```

**2. Structured JSON / Python dict**
```json
{"id":"highs","kind":"external_library","iface":["cpp_lib","c_abi","python_pkg","cli_pipe"],
 "spec":{"op":"min c^T x s.t. l<=Ax<=u, x_I in Z (LP|MIP|QP)","props":["det","approx","lib","cli","parallel"]},
 "entry":{"header":"Highs.h","symbol":"Highs::run"},"license":"MIT"}
```
`id` names the entry. `iface` lists ports. `spec.op` is the transform. `entry` is the call site.

**3. Belisarius compact spec**
```text
highs := external_library                 # id and kind
iface := cpp_lib|c_abi|python_pkg|cli_pipe
spec.op := min c^T x s.t. l<=Ax<=u, x_I in Z (LP|MIP|QP)
spec.props := det,approx,lib,cli,parallel # det = deterministic
status := unset                           # optional; candidate|verified|...
probe := none                             # optional argv check
```

**4. SieveIR retrieval IR**
```text
H v=1 q=highs nsrc=1 nrec=1 asof=2026-12-29  # H header
$1 k=highs t=docs d=2026-12-29 host=github.com  # $n interned source
! $1 attr=op val=LP_MIP_QP c=1  # ! kept fact
# ^ contradiction  - prune  ? bound  > relation
```

**5. HGP v1 agent frame**
```text
HGP 1
TYPE: DIRECTIVE          # DIRECTIVE asks
TASK: verify-highs
TYPE: RESULT             # RESULT answers
STATUS: SUCCESS          # SUCCESS|PARTIAL|FAILURE|REJECTED|ABORTED
# error_class on failure: E_FAIL | E_GAP | E_ENV
```

**6. PDA assembly+math digest**
```text
.PDA highs                                 # digest block
.SYM $op := min c^T x s.t. l<=Ax<=u        # local symbol table
CLM highs solves $op !C @highs.json        # claim; !C = cited; @loc = source
.FLG none                                  # contradictions, gaps, unknowns
.LOG facts=1 repairs=0                     # verification counts
.END
```
