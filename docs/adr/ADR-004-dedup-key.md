# ADR-004 — Dedup Key: Normalised Email + Job Title

**Status:** Accepted  
**Date:** 2026-12-10

---

## Context

We need to identify duplicate applications — the same person applying to the same job — across rows that may have different name spellings, casing, or whitespace.

## Decision

The dedup key is `normalize(email) + "||" + normalize(job_title)`. When email is blank, fall back to `normalize(name) + "||" + normalize(job_title)`, with a warning.

## Reasons

- Email is the only truly canonical identifier in the export; names are inconsistent (`Dana Wu` vs `dana  wu`).
- Job title distinguishes the same person applying to two different roles — those are separate applications and must not be merged (Lena Lee applies to 3 jobs; all 3 are real).
- Using name as primary key would silently merge two different people who share a name.
- The fallback to name-only is narrow (email blank) and always warned, so the office manager can verify.

## Consequences

A candidate with no email and an ambiguous name might not be deduplicated. That row is flagged in the Data quality report. This is the safest failure mode — it over-counts rather than silently drops.
