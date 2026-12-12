# What to Build Next

---

## Step 0 — Fix the data gap (not code, highest value)

Get the customer to add `Hired` / `Offer Accepted` as a status in Discovered. Until then, every manager's tab has false positives at the most important funnel stage — an accepted offer looks stuck forever at "Offer Sent." This is a 30-minute conversation, zero code.

---

## Step 1 — Dynamic manager list

Right now `managers.csv` is a file someone has to edit manually. The real friction: when a new manager joins or someone's email changes, the office manager can't fix it herself without touching a CSV.

Two options in ascending order of effort:

- **Admin command:** `python stuck_candidates.py --add-manager "Dana Wu" dana.wu@example.com` writes to managers.csv. No UI, but accessible to a non-technical user.
- **Simple web form:** one HTML page, no framework, that reads and writes managers.csv. The office manager bookmarks it and edits from a browser.

---

## Step 2 — Auto-pull (remove the export step)

Discovered likely has a webhook or REST API. Wire the tool to pull from it on a schedule instead of waiting for a file to be dropped. The office manager never has to touch the terminal.

If there is no API, a watched folder is a good interim: the office manager drops the file, the tool runs automatically via a filesystem watcher.

---

## Step 3 — Auto-push (remove the email step)

`managers.csv` already has every email address. Add SMTP config to `settings.yaml` (host, port, sender, credential). After the run, each manager gets their tab as a formatted HTML email. The office manager's only action on Monday becomes: check that it ran.

If email is not the right channel, the same dispatch layer can post to Slack (one webhook URL per manager) or write back into Discovered via API.

---

## Step 4 — Better week-over-week

The current gap: if the office manager skips a week, everyone shows as "new this week" because `history.json` only stores the last run.

**Short fix:** store a stack of the last N runs in history.json (4 weeks is enough). If a candidate key appears in any of them, label it "still stuck" not "new." No new dependency, a few more bytes per run.

**Proper fix:** replace history.json with a SQLite database (`history.db`). One table: `run_date, candidate_key, days_stuck, first_seen_date`. SQLite ships with Python — no new install.

This unlocks a qualitatively different signal: "this candidate has been stuck for 3 weeks despite appearing on the manager's list every Monday." The `first_seen_date` survives skipped weeks, re-exports, and anything else. The short fix can't do that.

---

## At 200 customers

The pipeline itself is already ATS-agnostic — every customer-specific value lives in config. What changes per customer:

- **Reader adapter** (one page of code): maps their ATS column names onto the pipeline's internal field names.
- **History store**: flat JSON works on one machine. At scale, history moves to a database table (one row per candidate key per run, tenant-scoped).
- **Writer**: some customers will want Slack instead of Excel, or results posted back into the ATS. The writer becomes a pluggable adapter.

Adding customer 201: create a config folder, write a one-page reader adapter, register them. No pipeline code changes.

**Known gaps to harden before calling this a platform:**

- The dedup key breaks if a customer's ATS does not export email addresses. Needs a fallback key (name + job) and a warning.
- The week-over-week comparison assumes consistent scheduling. The SQLite fix above solves this for all customers at once.
