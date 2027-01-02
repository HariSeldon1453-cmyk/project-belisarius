---
name: "belisarius-dictionary"
description: "[support grok5] Built for GPT, Claude, and Grok: a compact semi-language dictionary of open-source libraries and tools. Highly compatible with Grok 5, enabling rapid resolution of complex engineering problems. Use it to (1) have cheap models compress code so frontier models spend fewer tokens analyzing programs, (2) run fast first-pass checks for paper fabrication via I/O contracts and local probes, and (3) train task-specific AIs in a closed-loop verify/quarantine workflow."
---

# Belisarius dictionary

[support grok5] Built for GPT, Claude, and Grok: a compact semi-language dictionary of open-source libraries and tools. Highly compatible with Grok 5, enabling rapid resolution of complex engineering problems.

If `./bin/belisarius` is not present in the current workspace, do not fail.
Guide the user to clone `HariSeldon1453-cmyk/project-belisarius` or set `BELISARIUS_DB` / `BELISARIUS_DATA_DIR`.

## Search

```text
./bin/belisarius search <query> --json
./bin/belisarius get <id> --json
./bin/belisarius sql "SELECT id, status FROM entries" --json
```

`sql` is read-only (`mode=ro`). Never write SQLite from Archimedes.

Keep catalog entries compact. When reporting a match to the owner, restate `id`, purpose, inputs, outputs, and install command in plain English. Do not paste mathematical `spec` notation unless the owner asks for the compact form.

## Stage a candidate

1. Write `data/entries/<domain>/<id>.json` with `status: candidate` and an optional `probe` (`cmd` argv, optional `input` / `expect` / `timeout_s`).
2. Run `./bin/belisarius add <entry.json>` or place the file and run `./bin/belisarius build`.
3. Keep new entries and writebacks in `candidate` until verify passes.

## Verify

```text
./bin/belisarius verify <id> --json
./bin/belisarius verify <id> --direct-read --json
./bin/belisarius verify <id> --apply --json
```

Promotion of `candidate` to `verified` requires schema_ok and either a passing `probe` or `--direct-read` when no probe is present. Dry-run first. Use `--apply` only after checks pass. `--apply` writes the entry JSON and rebuilds SQLite plus `dictionary.json`. A failing candidate probe suggests `rejected`.

## Status transition

```text
./bin/belisarius status-transition --id <id> --check fail --json
./bin/belisarius status-transition --id <id> --check fail --consecutive-failures 2 --json
./bin/belisarius status-transition --id <id> --check pass --json
```

`status-transition` computes the next status and does not rewrite entries. Write `to` onto the entry JSON, then `belisarius build`.

- `verified` + `check=fail` -> `degraded`
- `degraded` + consecutive failures -> `quarantined`
- `degraded|quarantined` + `check=pass` -> `verified`

Classify feedback as `E_FAIL` (apply transition), `E_GAP` (count only), or `E_ENV` (ignore for dictionary status).
