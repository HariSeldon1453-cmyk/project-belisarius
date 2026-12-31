---
name: verify-entry
description: Dry-run belisarius verify, then apply only after validator.py and probe pass.
---

# Verify entry

1. Run `./bin/belisarius verify <id> --json` (dry-run). Confirm `passed` is true and `errors` is empty.
2. If the entry has no `probe`, promotion also needs `--direct-read`.
3. If the dry-run fails, leave the entry as `candidate` or follow the suggested status; do not pass `--apply`.
4. If the dry-run suggests `verified`, run `./bin/belisarius verify <id> --apply --json` (add `--direct-read` when required). `--apply` rebuilds SQLite and `dictionary.json`.
5. Report `from`, `suggested_status` / applied status, and `reason`.
