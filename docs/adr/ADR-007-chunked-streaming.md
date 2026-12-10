# ADR-007 — Large-File Handling: Chunked Streaming Read

**Status:** Accepted  
**Date:** 2026-12-10

---

## Context

The robustness requirement calls out a 10,000+ row file. A naïve `pandas.read_csv()` loads the entire file into memory before any processing begins.

## Decision

Use `pandas.read_csv(..., chunksize=1000)` to iterate in 1 000-row batches. The profiler, normalizer, and deduplicator accumulate state across chunks; the classifier and writer consume the final accumulated set.

## Reasons

- A 10 k-row CSV at ~200 bytes/row is ~2 MB — small enough to load whole, but the customer's "large file" requirement signals the tool should not silently fail on future growth.
- Chunk-reading keeps peak memory bounded regardless of file size.
- `pandas` is already the natural choice for CSV handling in this stack; `chunksize` adds no new dependency.
- Reading row-by-row in pure Python would be slower and more complex than chunked `pandas`.

## Consequences

The deduplicator must accumulate all rows before merging (duplicates can span chunks). This means peak memory is proportional to the number of unique `(email, job)` keys, not the raw row count — acceptable for ATS data at any realistic scale.

**Test:** a generated 10 k-row fixture is included in `tests/fixtures/large_10k.csv` and is part of the standard test run.
