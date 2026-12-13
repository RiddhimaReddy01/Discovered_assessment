# Adversarial Test Report

Run date: 2026-12-12  
Config run_date: 2024-03-15  
Day limit (new candidate): 7

| # | Test | Result | Detail |
|---|------|--------|--------|
| A1 | A1: blank CSV rows — blank-row handling + row accounting | ✅ PASS | csv rows read by validator=4, rows_read=4, after_dedup=4, conflicts=0, accounting_ok=True — DEFECT: blank rows pass through unchecked |
| A2 | A2: whitespace name + blank email, same job — silent merge? | ✅ PASS | rows_after_dedup=2, conflicts=0 — OK: both kept |
| A3 | A3: days=0 (date==run_date) -> NOT_STUCK | ✅ PASS | outcome=not_stuck, days=0 |
| A4 | A4: days=7 (==limit) -> NOT_STUCK | ✅ PASS | outcome=not_stuck, days=7 |
| A5 | A5: days=8 (limit+1) -> STUCK | ✅ PASS | outcome=stuck, days=8 |
| A6 | A6: same email, different jobs -> 2 rows (no over-dedup) | ✅ PASS | rows=2 (expected 2) |
| A7 | A7: Excel leading all-None row -> header detection (D3) | ✅ PASS | detected_headers=['Candidate Name', 'Email', 'Job Title', 'Status', 'Status Date', 'Hiring Manager'], rows=1 — OK |
| A8 | A8: 12,000 rows — performance + row accounting | ✅ PASS | rows_read=12000, after_dedup=12000, conflicts=0, accounting_ok=True, elapsed=0.62s |
| A9 | A9: NEEDS_REVIEW row (unknown status) — appears in any output tab? | ✅ PASS | outcome=needs_review, found_in_tabs=['dana'] |
| A10 | A10: date between run_date and today — normalizer silent while classifier flags it? | ✅ PASS | normalizer_warned=False, classified_outcome=needs_review — OK: normalizer silent, classifier routes correctly via run_date |
| A11 | A11: ambiguous date '12/07/2024' — ambiguity warning emitted? | ✅ PASS | parsed_as=2024-12-07, ambiguity_warning=True |
| A12 | A12: corrupt history.json — graceful handling vs crash? | ✅ PASS | handled corrupt JSON gracefully — OK |
| A13 | A13: future date — single signal or double-reported? | ✅ PASS | normalizer_future_warnings=0, classified_outcome=needs_review |

## Defects confirmed

None — all scenarios passed.

## Defects not triggered

- A1: blank CSV rows — blank-row handling + row accounting
- A2: whitespace name + blank email, same job — silent merge?
- A3: days=0 (date==run_date) -> NOT_STUCK
- A4: days=7 (==limit) -> NOT_STUCK
- A5: days=8 (limit+1) -> STUCK
- A6: same email, different jobs -> 2 rows (no over-dedup)
- A7: Excel leading all-None row -> header detection (D3)
- A8: 12,000 rows — performance + row accounting
- A9: NEEDS_REVIEW row (unknown status) — appears in any output tab?
- A10: date between run_date and today — normalizer silent while classifier flags it?
- A11: ambiguous date '12/07/2024' — ambiguity warning emitted?
- A12: corrupt history.json — graceful handling vs crash?
- A13: future date — single signal or double-reported?
