# Test Baseline — stuck_candidates pipeline

Recorded: 2026-12-10  
Python: 3.11.9 | pytest: 8.1.1

## Run command

```
python -m pytest stuck_candidates/tests/ -v --tb=short
```

## Result: 47 passed, 0 failed

| Module | Test file | Tests | Result |
|---|---|---|---|
| classifier | test_classifier.py | 6 | PASS |
| comparator | test_comparator.py | 6 | PASS |
| deduplicator | test_deduplicator.py | 5 | PASS |
| normalizer | test_normalizer.py | 8 | PASS |
| profiler | test_profiler.py | 4 | PASS |
| validator | test_validator.py | 4 | PASS |
| row accounting (integration) | test_row_accounting.py | 2 | PASS |
| **integration** | **test_integration.py** | **12** | **PASS** |

### Integration test coverage

| Category | Tests |
|---|---|
| Happy path e2e | `test_happy_path_e2e` — all 6 outcome buckets, summary.xlsx created |
| ADR rules | day-limit boundary (`>` not `>=`), terminal→finished, no-manager→stuck_unassigned, unknown-status→needs_review |
| Edge cases / invalid input | empty CSV, missing required column, duplicate dedup + invariant, malformed date→age_unknown |
| Downstream failures | missing config raises FileNotFoundError, missing managers.csv silent, corrupt history.json raises JSONDecodeError |

## Uncovered modules

`reader.py` and `stuck_candidates.py` (CLI entry point / arg parsing) have no dedicated test file.
