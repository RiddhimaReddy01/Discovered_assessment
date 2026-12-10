# ADR-003 — Conflict Resolution: Latest Status Date Wins

**Status:** Accepted  
**Date:** 2026-12-10

---

## Context

When two rows share the same `(email, job)` key but have different statuses or dates, we must pick one to keep. The deduplicator needs a deterministic, defensible rule.

## Decision

Keep the row with the latest `Status Date`. If dates are equal (or both blank), keep the row furthest along the pipeline. Flag every conflict in the Data quality report with both rows shown.

## Reasons

- The most recent event is the most reliable signal of where a candidate actually stands.
- Stage-based tiebreaking (furthest stage wins) would silently advance a candidate who was legitimately reset.
- The Tara Reyes case in the sample data proves this: `Offer Sent` on Nov 24 → `New candidate` on Nov 30 is a backward move; the latest date (Nov 30) is kept and flagged, giving a human the final call.
- Keeping and flagging (rather than silently picking) is the only approach that cannot lose real data.

## Consequences

A backward-move row gets the label "history looks odd, please confirm" in the Data quality tab. The office manager must review flagged rows — this is a feature, not a bug: the tool surfaces ambiguity instead of hiding it.
