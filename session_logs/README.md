# Session Logs Index

12 JSONL raw agent logs (Phase 1) + 2 markdown summaries (Phase 2).

Each JSONL file is one Claude Code session exported verbatim. The markdown files are
hand-written summaries because the Phase 2 sessions were not exported as JSONL.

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

## Phase 2 — 2026-12-12 / 2026-12-13 (judge feedback → implementation)

Raw JSONL exports were not saved for Phase 2 sessions. Summaries below were written
immediately after each session.

| File | Date | What happened |
|------|------|---------------|
| `session_2026-12-12.md` | Dec 12 | Adversarial bug hunt A9–A13: 6 bugs found by code review, 5 adversarial tests written red-first, 4 fixes applied, all 13 adversarial tests green by end of session |
| `session_2026-12-13-phase2-tests.md` | Dec 13 | Test-first Phase 2 development: baseline 60/74 passing, 12 expected Phase 2 failures written red-first, full implementation (router, per-manager workbooks, emailer, assign sub-command), all tests green |

> **Note for reviewer:** if you need raw JSONL evidence for Phase 2, the Dec 12-13 sessions
> can be exported from Claude Code's local history (`~/.claude/projects/*/` on the submitter's
> machine). The markdown summaries above document the same work with verbatim user prompts.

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
