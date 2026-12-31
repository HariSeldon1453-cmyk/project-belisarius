# Algorithm core

This note describes only behavior present in the current tree. JSON files under `data/entries/` remain the source of truth.

## 1. Normalized FTS5 symbolic retrieval

`schema/belisarius.sql` creates `entries_fts` with a `search_text` column and `tokenize = 'porter unicode61 tokenchars ''_'''`. Porter stemming lets morphological queries such as `tokenize` match indexed tokens such as `tokenizer`.

`belisarius/storage.py`:

- `SEARCH_TOKEN_MAP` rewrites `!ct` to `not_ct`, `c^T` to `c_transpose`, `->` to `maps_to`, `<-` to `assigned_from`, and `::` to `_`.
- `normalize_search_text()` applies that map, then keeps original word pieces from the stripped text.
- `entry_search_text()` builds the indexed `search_text` value during `SQLiteStorage.build()`.
- `fts_query()` applies the same map to the user query. An empty token list makes `SQLiteStorage.search_raw()` return `[]`.
- `search_raw()` matches only `search_text`, then pushes structured filters through `_filter_sql()` (`domain`, `kind`, `source_tier`, `status`, `license`, `lang`, `iface`, `prop`) as SQL `WHERE` / `EXISTS` clauses.

`belisarius/search.py` `SearchEngine.search()` forwards the query and filters to that storage path. `bin/belisarius search -- '<query>'` accepts queries that start with `-`.

## 2. Cybernetic verification state machine

Statuses are `candidate`, `verified`, `degraded`, `quarantined`, and `rejected` (`schema/entry.schema.json`, `belisarius/lifecycle.py`).

`belisarius/cli.py`:

- `cmd_add()` forces `status` to `candidate` before write and rebuild.
- `cmd_verify()` schema-checks with `validator.validate_entry()` and `validator.check_layout()`.
- Candidate promotion to `verified` requires schema_ok and either a passing probe or `--direct-read` when no probe is present. A failing probe is not overridden by `--direct-read`.
- `cmd_verify(..., --apply)` writes the entry JSON, then `_rebuild()`.
- `cmd_status_transition()` calls `lifecycle.next_status()` and does not rewrite entries.

`lifecycle.next_status()` transitions:

- `candidate` + pass + `direct_read` -> `verified`
- `candidate` + fail -> `rejected`
- `verified` + fail -> `degraded`
- `degraded` + consecutive failures >= 2 -> `quarantined`
- `degraded` or `quarantined` + pass -> `verified`
- `rejected` stays `rejected` unless `human_override`

`belisarius/validator.py` `run_probe()` executes `probe.cmd` with `subprocess.run(..., shell=False)` and a timeout.

Feedback routing is specified in `commands/sync-feedback.md`: `E_FAIL` applies `status-transition`; `E_GAP` is counted only; `E_ENV` is ignored for dictionary status. The CLI does not classify those events itself.

Rebuild path: `cli._rebuild()` -> `collect_valid()` -> `SQLiteStorage.build()` writes `data/db/belisarius.sqlite.tmp`, then `tmp.replace()` onto the live DB, then `_write_dictionary()`. `cli._sync_web_dictionary()` copies `data/db/dictionary.json` to `web/data/dictionary.json` when the default dictionary path is used.

## 3. Read-only isolation and digest integrity

`SQLiteStorage._connect_ro()` opens `mode=ro` and sets `PRAGMA query_only = ON`.

`SQLiteStorage.query_sql()` allows only `SELECT` or `WITH`, rejects stacked statements, and installs an authorizer that permits `SQLITE_SELECT`, `SQLITE_READ`, `SQLITE_FUNCTION`, `SQLITE_RECURSIVE`, plus a short PRAGMA allowlist.

`digest_sources()` SHA-256 hashes sorted entry JSON files plus `schema/belisarius.sql`. `SQLiteStorage.build()` stores that digest in `meta.source_digest` and in `dictionary.json`.

`cli.cmd_check()` fails when the live source digest differs from SQLite `meta` or `dictionary.json`, when entry ids or FTS row counts diverge, or when the dictionary file is missing or invalid JSON. On the default data path, the web dictionary is a byte copy of `data/db/dictionary.json` after rebuild; `check` does not hash the web file separately.

## 4. Verbatim sidecar records

Dictionary entries stay under `data/entries/`. Opaque ASCII payloads live under `data/verbatim/` and compile into `verbatim_records` (`schema/belisarius.sql`).

`storage.load_verbatim()` reads each file as UTF-8 bytes with no rewrite. `SQLiteStorage.build()` inserts `id`, `source_path`, `body`, and `sha256`. `cli.source_digest()` includes those files. `cli.cmd_check()` requires SQLite `body` and `sha256` to match the source files. Read the rows with `belisarius sql "SELECT id, body FROM verbatim_records"`.

## 5. Per-model failure-pattern slots

Editable forms live at `data/failure_patterns/{grok,claude,gpt,gemini,deepseek,other}.json` and compile into `failure_patterns`. `cli.cmd_failure_get()` reads one slot or `--all` from SQLite. `cli.cmd_failure_append()` requires `--actor` or `BELISARIUS_ACTOR_SLOT` to equal the target slot, then appends verbatim text to that slot's source JSON and `_rebuild()`. A mismatched actor exits nonzero. `cli.cmd_check()` requires the six slots and matching `body`/`sha256`.
