# ADR-006 — Week-over-Week State: Flat JSON History File

**Status:** Accepted  
**Date:** 2026-12-10

---

## Context

The week-over-week view requires remembering which candidates were stuck on the previous run. We need to persist a small amount of state between runs.

## Decision

Write a `data/history.json` file at the end of each run containing only the matching keys and run date of stuck candidates. Read it at the start of the next run.

**Schema (minimal):**
```json
{
  "run_date": "2026-12-10",
  "stuck_keys": [
    {"key": "tara.reyes@example.com||hvac technician", "days_stuck": 14}
  ]
}
```

## Reasons

- A SQLite database or cloud store would be overengineered for a file that is at most a few hundred rows, written once a week.
- JSON is human-readable, diff-able in git, and requires no installation.
- The file holds only what the output already shows (keys + days) — no PII beyond what is already in the Excel files.
- If the file is deleted or missing, the tool runs fine and labels everything "first run".

## Consequences

If the office manager moves the tool to a new machine she must copy `data/history.json` or accept one "first run" cycle. The file should be in `.gitignore` if the repo is shared, since it contains candidate identifiers.

> **shortcut:** single-file history assumes one customer per install; a multi-tenant version needs history keyed by customer ID.
