# ADR-005 — Day Thresholds in settings.yaml

**Status:** Accepted  
**Date:** 2026-12-10

---

## Context

"Stuck" is defined per-status by a day limit (e.g. `Assessment Completed` → 3 days). The customer's message says "more than a week" but doesn't specify every status. The numbers will need tuning once the customer sees the first output.

## Decision

Day limits (and the list of terminal statuses) live in `config/settings.yaml`, not in source code. The classifier reads the file at startup.

## Reasons

- The customer explicitly said the numbers are negotiable.
- A YAML edit takes 30 seconds; a code change requires a developer, a re-deploy, and testing.
- Putting them in code means every customer who needs different thresholds requires a code fork — reuse across 200 customers is an explicit goal.
- YAML is human-readable and editable without programming knowledge.

## Consequences

The classifier must validate the config at startup and give a clear error if a required status is missing or a value is non-positive. A malformed `settings.yaml` should stop the run with a plain message, not a Python traceback.
