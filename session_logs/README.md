# Session Logs Index

23 JSONL raw agent logs (Phase 1 + Phase 2) + 2 markdown summaries.

Each JSONL file is one Claude Code session exported verbatim from `~/.claude/projects/`.
The markdown files are hand-written summaries written at the time; the raw JSONL for the
same Phase 2 work is now also present in this folder.

---

## Phase 1 — 2026-12-10 / 2026-12-11 (build from scratch)

Chronological order. All sessions on Dec 10 unless noted.

| File | Start (UTC) | What happened |
|------|-------------|---------------|
| `a9593872-...jsonl` | 21:16 | Initial exploration — read `product_understanding.md`, flagged open questions about edge cases (candidates who leave / re-apply) |
| `c37ada9d-...jsonl` | 21:27 | Read exercise brief; established problem scope and what "stuck" means |
| `ea07befd-...jsonl` | 22:00 | HLD first draft — architecture diagram, component table, row accounting invariant |
| `bbb1d16e-...jsonl` | 22:08 | HLD iteration — data flow contract, deduplication key decision |
| `926e1140-...jsonl` | 22:22 | HLD review — ADR cross-check, component responsibilities finalised |
| `0b1c36da-...jsonl` | 22:26 | Comparator tests — week-over-week diff logic |
| `497ffb94-...jsonl` | 22:32 | Profiler implementation — row accounting counts |
| `f67763ff-...jsonl` | 22:44 | Product understanding — customer questions finalised (14 PM-level questions added) |
| `505f175d-...jsonl` | 22:49 | Happy path test + idempotency + ADR validation against sample data; `corrections_found.txt` written here (real `UnicodeEncodeError` caught and fixed live) |
| `61b5552c-...jsonl` | 23:43 | Ponytail code review — full pipeline read, dead code removed, edge cases hardened |
| `b4b56aec-...jsonl` | **Dec 11** 00:05 | Late continuation — re-read exercise brief, README rewrite |
| `e75a93a9-...jsonl` | **Dec 11** 01:29 | README finalised; "What to build next" section added |

**Supporting file:** `corrections_found.txt` — terminal output from session `505f175d` showing a real `UnicodeEncodeError` caught and resolved during Phase 1 testing.

---

## Phase 2 — 2026-12-11 / 2026-12-12 / 2026-12-13 (judge feedback → implementation)

Raw JSONL files recovered from `~/.claude/projects/` and added to this folder.
Markdown summaries were written at the time and remain for readability.

| File | Date (local) | Size | What happened |
|------|-------------|------|---------------|
| `d6576b32-...jsonl` | Dec 11 00:07 | 0.78 MB | Early Phase 2 planning — judge feedback read, output format spec |
| `d3a6a143-...jsonl` | Dec 11 18:34 | 0.25 MB | Routing design — per-manager workbook spec, three-bucket router design |
| `e6cb2d05-...jsonl` | Dec 11 18:39 | 1.17 MB | Adversarial bug hunt A9–A13: 6 bugs found by code review, 5 red tests written, 4 fixes applied |
| `2965548f-...jsonl` | Dec 12 13:01 | 0.25 MB | Phase 2 test suite baseline — 60/74 passing, 12 red Phase 2 tests written |
| `ce4c30ce-...jsonl` | Dec 12 12:18 | 0.77 MB | router.py + route_issues — three-bucket split, key_lookup, stale-index guard |
| `1d33b7ea-...jsonl` | Dec 12 14:17 | 0.33 MB | writer.py Phase 2 — per-manager workbooks, unassigned workbook, row accounting |
| `466d335d-...jsonl` | Dec 12 19:01 | 0.74 MB | assign sub-command — interactive prompt, job-title grouping, assignments.csv append |
| `b323d97a-...jsonl` | Dec 12 20:14 | 1.04 MB | emailer.py — SMTP delivery, --eml-dir flag, office manager Email B, failure isolation |
| `2c42c801-...jsonl` | Dec 12 23:44 | 0.47 MB | End-to-end test + managers.csv role column + proof runs on messy_input.csv |
| `51f0df5d-...jsonl` | Dec 13 00:26 | 1.17 MB | test_e2e.py + test_assign.py — full E2E suite, all tests green |
| `19252d5e-...jsonl` | Dec 13 00:51 | 1.13 MB | Phase 2 final QA — 13 adversarial tests all pass, proof run verified |

**Markdown summaries (same work, more readable):**

| File | What it covers |
|------|----------------|
| `session_2026-12-12.md` | Adversarial bug hunt A9–A13 — 4 fixes, test results |
| `session_2026-12-13-phase2-tests.md` | Test-first Phase 2 implementation — baseline, red tests, full implementation |

---

## How to read a JSONL file

Each line is one JSON object. Useful fields:

```
{ "type": "user",      "message": { "content": "..." }, "timestamp": "..." }
{ "type": "assistant", "message": { "content": [...] }, "timestamp": "..." }
```

Quick way to print just the user turns:

```bash
python3 -c "
import json, sys
for line in open(sys.argv[1], encoding='utf-8', errors='replace'):
    d = json.loads(line)
    if d.get('type') == 'user':
        c = d['message']['content']
        if isinstance(c, list): c = next((x['text'] for x in c if x.get('type')=='text'), '')
        print(c[:200], '\n---')
" session_logs/a9593872-b7c3-4ac3-9853-6c2a2daa016b.jsonl
```
