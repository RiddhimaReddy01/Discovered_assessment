# Adversarial Test Report

Run date: 2026-12-10  
Config run_date: 2024-03-15  
Day limit (new candidate): 7

| # | Test | Result | Detail |
|---|------|--------|--------|
| A1 | A1: blank CSV rows — blank-row handling + row accounting | ✅ PASS | csv rows read by validator=4, rows_read=4, after_dedup=2, conflicts=2, accounting_ok=True — DEFECT: blank rows pass through unchecked |
| A2 | A2: whitespace name + blank email, same job — silent merge? | ❌ FAIL | rows_after_dedup=1, conflicts=1 — DEFECT: distinct anonymous candidates silently merged |
| A3 | A3: days=0 (date==run_date) -> NOT_STUCK | ✅ PASS | outcome=not_stuck, days=0 |
| A4 | A4: days=7 (==limit) -> NOT_STUCK | ✅ PASS | outcome=not_stuck, days=7 |
| A5 | A5: days=8 (limit+1) -> STUCK | ✅ PASS | outcome=stuck, days=8 |
| A6 | A6: same email, different jobs -> 2 rows (no over-dedup) | ✅ PASS | rows=2 (expected 2) |
| A7 | A7: Excel leading all-None row -> header detection (D3) | ❌ FAIL | detected_headers=['', '', '', '', '', ''], rows=2 — DEFECT: all-None row consumed as headers |
| A8 | A8: 12,000 rows — performance + row accounting | ✅ PASS | rows_read=12000, after_dedup=12000, conflicts=0, accounting_ok=True, elapsed=0.52s |

## Defects confirmed

- **A2: whitespace name + blank email, same job — silent merge?**: rows_after_dedup=1, conflicts=1 — DEFECT: distinct anonymous candidates silently merged
- **A7: Excel leading all-None row -> header detection (D3)**: detected_headers=['', '', '', '', '', ''], rows=2 — DEFECT: all-None row consumed as headers

## Defects not triggered

- A1: blank CSV rows — blank-row handling + row accounting
- A3: days=0 (date==run_date) -> NOT_STUCK
- A4: days=7 (==limit) -> NOT_STUCK
- A5: days=8 (limit+1) -> STUCK
- A6: same email, different jobs -> 2 rows (no over-dedup)
- A8: 12,000 rows — performance + row accounting
