# Stuck Candidates Tool — High-Level Design

_Last updated: 2026-12-10_

---

## 1. System Overview

**Context.** A 60-person home services company exports weekly applicant data from their ATS (Discovered). An office manager spends ~2 hrs/week manually finding stuck candidates and emailing each hiring manager their list. This tool replaces that manual process.

**What the tool does.** Given one CSV export, it produces one Excel workbook per hiring manager (why stuck, days stuck, suggested next action) plus a summary workbook for the office manager. One command, runs in seconds.

**Design goals (ranked).**
1. **Correct before clever** — every row is accounted for; nothing silently dropped.
2. **Robust to messy input** — handles all data quality issues the customer described.
3. **Transparent** — every cleaning decision is visible in the output.
4. **Configurable without code** — day limits and manager emails live in flat config files.
5. **Portable** — runs on any machine with Python 3.10+ in under 10 minutes of setup.

**Out of scope (v1).** Email dispatch, ATS API integration, multi-tenant SaaS hosting, authentication, a UI, scheduling/cron.

---

## 2. Architecture Diagram

```mermaid
flowchart TD
    A([CSV Export]) --> B[File Reader\nchunked / streaming]
    B --> C{Structure Validator}
    C -- missing required col --> STOP([Stop: plain error])
    C -- empty file --> STOP2([Stop: no applicants])
    C -- ok --> D[EDA Profiler\nrow count · col stats · date range]
    D --> E[Normalizer\ndates · status · names · emails]
    E --> F[Deduplicator\nkey = email + job title]
    F --> G[Stuck Rules Engine\nper-status day limits]
    CFG([settings.yaml]) --> G
    G --> H[Week-over-Week Comparator]
    HIST[(history.json\nprevious run)] <--> H
    H --> OUT1[Per-manager .xlsx\none file per manager]
    H --> OUT2[Summary .xlsx\noffice manager]
    MGR([managers.csv\nname → email]) --> OUT1
    MGR --> OUT2

    style STOP fill:#f88,stroke:#c00
    style STOP2 fill:#f88,stroke:#c00
    style CFG fill:#ffe,stroke:#aa0
    style MGR fill:#ffe,stroke:#aa0
    style HIST fill:#e8f4ff,stroke:#06c
```

---

## 3. File Layout

```
stuck_candidates/
├── stuck_candidates.py     # CLI entry point
├── pipeline/
│   ├── reader.py           # chunked CSV reader
│   ├── validator.py        # structure checks
│   ├── profiler.py         # EDA / row accounting
│   ├── normalizer.py       # dates, status, names, emails
│   ├── deduplicator.py     # merge rules
│   ├── classifier.py       # stuck rules engine
│   ├── comparator.py       # week-over-week diff
│   └── writer.py           # Excel output
├── config/
│   ├── settings.yaml       # day limits per status
│   └── managers.csv        # name → email mapping
├── data/
│   └── history.json        # written/read each run
├── tests/
│   ├── test_normalizer.py
│   ├── test_deduplicator.py
│   ├── test_classifier.py
│   └── fixtures/           # sample, messy, empty, large CSVs
└── README.md
```

---

## 4. Component Responsibilities

| Component | Input | Output | Key behaviour |
|-----------|-------|--------|---------------|
| **reader.py** | file path | iterator of raw dicts | reads in 1 000-row chunks so a 10 k-row file never loads fully into memory |
| **validator.py** | raw dicts + headers | validated dicts or hard stop | finds required columns by name (not position); stops on missing col or empty file; lists unknown extra columns |
| **profiler.py** | validated dicts | `DataProfile` dataclass | counts rows per status and per manager; records date range; run before normalization so messy values are visible |
| **normalizer.py** | validated dicts | normalised dicts + `List[Warning]` | parses ISO / US / written / Excel dates; lowercases status; builds match keys for names and emails; never raises, always warns |
| **deduplicator.py** | normalised dicts | deduplicated dicts + `List[Conflict]` | groups by `(email_norm, job_norm)`; applies latest-date-wins; keeps backward-move rows and flags them; passes multi-job rows through unchanged |
| **classifier.py** | deduplicated dicts + `settings.yaml` | classified dicts with `outcome`, `days_stuck`, `reason`, `next_action` | reads thresholds from config; assigns one outcome per row; computes `days_stuck = run_date − status_date`; `Rejected` → finished; unknown status → needs-review |
| **comparator.py** | classified dicts + `history.json` | classified dicts with `wow_label`; writes new `history.json` | labels each stuck row as new / still-stuck / moved-on / dropped; on first run labels all "first run" and writes the history file |
| **writer.py** | classified + labelled dicts + `managers.csv` | `.xlsx` files | one workbook per manager, groups by reason ordered closest-to-hire first; one summary workbook with tabs: each manager, Unassigned, Needs-a-check, Week-over-week, Data quality |

---

## 5. Data Flow Contract

Each stage returns `(rows, issues)`. Issues accumulate through the pipeline and are flushed to the Data quality tab at the end. No stage mutates its input or raises for recoverable data problems — it annotates and passes on.

---

## 6. Configuration

**settings.yaml** (customer-editable, no code change needed):
```yaml
run_date: auto          # or YYYY-MM-DD to override
day_limits:
  New candidate: 7
  Send Assessment: 7
  Assessment Completed: 3
  Interview Requested: 3
  Interview Scheduled: 7
  Offer Sent: 7
terminal_statuses:
  - Rejected
```

**managers.csv** (one row per manager):
```
normalized_name,display_name,email
dana wu,Dana Wu,dana.wu@example.com
mike torres,Mike Torres,mike.torres@example.com
```

---

## 7. Row Accounting Invariant

Before writing any output the tool verifies:

> `rows_read = stuck + stuck_unassigned + age_unknown + not_stuck + finished + needs_review + merged_duplicates`

If the numbers diverge the tool stops and prints the discrepancy instead of sending partial output.
