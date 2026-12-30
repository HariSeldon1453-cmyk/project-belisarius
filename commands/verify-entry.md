---
name: verify-entry
description: Dry-run belisarius verify, then apply only after validator.py and probe pass.
---

# Verify entry

1. Run `./bin/belisarius verify <id> --json` (dry-run). Confirm `passed` is true and `errors` is empty.
2. If the dry-run fails, leave the entry as `candidate` or follow the suggested status; do not pass `--apply`.
3. If the dry-run passes, run `./bin/belisarius verify <id> --apply --json`.
4. Run `./bin/belisarius build` so SQLite and `dictionary.json` match the updated entry JSON.
5. Report `from`, `suggested_status` / applied status, and `reason`.
