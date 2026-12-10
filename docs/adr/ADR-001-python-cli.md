# ADR-001 — Runtime: Python CLI

**Status:** Accepted  
**Date:** 2026-12-10

---

## Context

The office manager already has a manual weekly workflow. We need to replace it, not redesign it. She runs the tool herself on her own machine; there is no IT department and no server budget.

## Decision

A Python CLI script (`python stuck_candidates.py export.csv`). No web server, no database, no container.

## Reasons

- Runs in under 10 minutes of setup (`pip install -r requirements.txt`).
- No persistent process to maintain or secure.
- The input is already a local file (the CSV export she downloads).
- Output is local Excel files she can immediately attach to emails.
- A web app would require hosting, auth, and ongoing ops for a weekly batch job.

## Consequences

No browser UI. The office manager needs Python installed. For v2, a simple `run.bat` / `run.sh` wrapper and a packaged executable (PyInstaller) can remove even that requirement.
