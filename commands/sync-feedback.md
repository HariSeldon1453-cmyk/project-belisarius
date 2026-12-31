---
name: sync-feedback
description: Review E_GAP counts and apply E_FAIL status transitions; ignore E_ENV.
---

# Sync feedback

1. Collect runtime feedback and classify each event strictly as `E_FAIL`, `E_GAP`, or `E_ENV`.
2. Count `E_GAP` events and report the totals. Do not change dictionary status for `E_GAP`.
3. Ignore `E_ENV` for dictionary status transitions.
4. For each `E_FAIL`, run `./bin/belisarius status-transition --id <id> --check fail --json` (add `--consecutive-failures N` when known).
5. Write the returned `to` status onto `data/entries/<domain>/<id>.json`. Do not mutate `belisarius.sqlite` directly.
6. On recovery, run `./bin/belisarius status-transition --id <id> --check pass --json` and write `to` the same way.
7. Run `./bin/belisarius build && ./bin/belisarius check`.
8. Model-slot loop: any actor may read any slot with `./bin/belisarius failure-get <slot> --json` or `./bin/belisarius failure-get --all --json`. On failure or divergence, append only to the actor's own slot with `./bin/belisarius failure-append <slot> --actor <slot> --text '...'` (or `BELISARIUS_ACTOR_SLOT`). A mismatched actor is rejected with a nonzero exit. The next run reads the updated slot.
