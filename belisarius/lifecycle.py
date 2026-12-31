"""Dictionary API-drift lifecycle transitions (pure, deterministic).

`status` is the dictionary API-drift status: does the pinned upstream
API / license / symbol still match the recorded source?

It is strictly separate from Archimedes workflow run health
(healthy / degraded / quarantined computed from feedback events).
A dictionary `degraded` or `quarantined` entry is not an Archimedes
run-health verdict, and an Archimedes quarantine does not rewrite
dictionary `status`.
"""

from __future__ import annotations

STATUSES = ("candidate", "verified", "degraded", "quarantined", "rejected")
CHECKS = ("pass", "fail")


class LifecycleError(ValueError):
    pass


def next_status(
    current: str | None,
    check: str,
    *,
    consecutive_failures: int | None = None,
    direct_read: bool = False,
    human_override: bool = False,
    human_status: str | None = None,
) -> dict:
    """Return the next dictionary status without mutating stored entries.

    Rules:
    - candidate pass + direct_read -> verified
    - candidate pass without direct_read -> candidate
    - candidate fail -> rejected
    - 1st automated failure on verified -> degraded
    - consecutive automated failures (>= 2) on degraded -> quarantined
    - automated recovery pass on degraded / quarantined -> verified
    - rejected is human-only; automated checks never overwrite rejected
      unless human_override is explicit
    """
    if current is not None and current not in STATUSES:
        raise LifecycleError(f"invalid status {current!r}")
    if check not in CHECKS:
        raise LifecycleError(f"invalid check {check!r} (expected pass|fail)")
    if consecutive_failures is not None and consecutive_failures < 0:
        raise LifecycleError("consecutive_failures must be >= 0")

    if human_override:
        if human_status not in STATUSES:
            raise LifecycleError("human_override requires --to <status>")
        return {
            "from": current,
            "to": human_status,
            "changed": human_status != current,
            "reason": "human_override",
            "consecutive_failures": 0 if check == "pass" else (consecutive_failures or 0),
        }

    if human_status is not None:
        raise LifecycleError("--to requires --human-override")

    # rejected is sticky for automated checks
    if current == "rejected":
        return {
            "from": current,
            "to": "rejected",
            "changed": False,
            "reason": "rejected_human_only",
            "consecutive_failures": consecutive_failures or 0,
        }

    if check == "pass":
        if current == "candidate" and direct_read:
            nxt, reason = "verified", "direct_read_pass"
        elif current == "candidate":
            nxt, reason = "candidate", "candidate_requires_direct_read"
        elif current in ("degraded", "quarantined"):
            nxt, reason = "verified", "recovery_pass"
        elif current == "verified":
            nxt, reason = "verified", "still_verified"
        else:
            nxt, reason = current, "unset_status_unchanged"
        return {
            "from": current,
            "to": nxt,
            "changed": nxt != current,
            "reason": reason,
            "consecutive_failures": 0,
        }

    # check == fail
    if consecutive_failures is None:
        if current == "degraded":
            failures = 2
        elif current == "quarantined":
            failures = max(2, consecutive_failures or 2)
        else:
            failures = 1
    else:
        failures = consecutive_failures

    if current == "verified":
        # First automated failure on verified always lands on degraded.
        # Quarantine is reached only from degraded after consecutive failures >= 2.
        nxt, reason = "degraded", "first_automated_failure"
        if failures < 1:
            failures = 1
    elif current == "degraded":
        if failures >= 2:
            nxt, reason = "quarantined", "consecutive_failures"
        else:
            nxt, reason = "degraded", "degraded_failure_below_threshold"
    elif current == "quarantined":
        nxt, reason = "quarantined", "still_quarantined"
    elif current == "candidate":
        nxt, reason = "rejected", "candidate_failure_rejected"
    else:
        nxt, reason = current, "unset_status_unchanged"

    return {
        "from": current,
        "to": nxt,
        "changed": nxt != current,
        "reason": reason,
        "consecutive_failures": failures,
    }
