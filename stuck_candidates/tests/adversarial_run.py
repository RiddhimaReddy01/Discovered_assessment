#!/usr/bin/env python3
"""Adversarial test runner — 8 scenarios, results written to adversarial_report.md."""
import csv, os, sys, tempfile, time, traceback
import yaml

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from pipeline.normalizer import normalize
from pipeline.deduplicator import deduplicate
from pipeline.classifier import classify
from pipeline.validator import validate
from pipeline.reader import read_csv as _read_csv
from pipeline.models import Outcome

_CFG = {
    "run_date": "2024-03-15",
    "day_limits": {"new candidate": 7, "send assessment": 7, "offer sent": 7},
    "terminal_statuses": ["rejected"],
}
HEADERS = ["Candidate Name", "Email", "Job Title", "Status", "Status Date", "Hiring Manager"]


def _cfg(tmp):
    p = os.path.join(tmp, "s.yaml")
    with open(p, "w") as fh:
        yaml.dump(_CFG, fh)
    return p


def _run(raw, cfg):
    rows, _ = normalize(raw)
    rows_read = len(rows)
    rows, conflicts = deduplicate(rows)
    rows, _ = classify(rows, cfg)
    return rows, conflicts, rows_read


results = []


def test(name, fn):
    try:
        ok, detail = fn()
        status = "PASS" if ok else "FAIL"
    except Exception as e:
        ok, status, detail = False, "ERROR", f"{e}\n{traceback.format_exc()}"
    results.append((name, status, detail))
    print(f"[{status}] {name}")
    print(f"       {detail}\n")


# ── A1: blank CSV rows ────────────────────────────────────────────────────────
def a1():
    with tempfile.TemporaryDirectory() as tmp:
        cfg = _cfg(tmp)
        path = os.path.join(tmp, "t.csv")
        with open(path, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=HEADERS)
            w.writeheader()
            for _ in range(3):
                w.writerow({h: "" for h in HEADERS})
            w.writerow({"Candidate Name": "Alice", "Email": "a@x.com",
                        "Job Title": "Eng", "Status": "New Candidate",
                        "Status Date": "2024-03-01", "Hiring Manager": "dana"})
        hdrs, row_iter = _read_csv(path)
        rows_v, _ = validate(hdrs, row_iter)
        rows_n, _ = normalize(rows_v)
        rows_read = len(rows_n)
        rows_d, conflicts = deduplicate(rows_n)
        rows_c, _ = classify(rows_d, cfg)
        total = len(rows_c) + len(conflicts)
        ok = total == rows_read
        return ok, (f"csv rows read by validator={len(rows_v)}, rows_read={rows_read}, "
                    f"after_dedup={len(rows_d)}, conflicts={len(conflicts)}, "
                    f"accounting_ok={ok}"
                    + (" — DEFECT: blank rows pass through unchecked" if len(rows_v) == 4 else ""))

test("A1: blank CSV rows — blank-row handling + row accounting", a1)


# ── A2: whitespace name + blank email, same job, two rows ────────────────────
def a2():
    raw = [
        {"Candidate Name": "   ", "Email": "", "Job Title": "Eng",
         "Status": "New Candidate", "Status Date": "2024-03-01", "Hiring Manager": "dana"},
        {"Candidate Name": "   ", "Email": "", "Job Title": "Eng",
         "Status": "New Candidate", "Status Date": "2024-03-02", "Hiring Manager": "dana"},
    ]
    with tempfile.TemporaryDirectory() as tmp:
        rows, _ = normalize(raw)
        rows, conflicts = deduplicate(rows)
        both_kept = len(rows) == 2
        detail = (f"rows_after_dedup={len(rows)}, conflicts={len(conflicts)}"
                  + (" — DEFECT: distinct anonymous candidates silently merged" if not both_kept else " — OK: both kept"))
        return both_kept, detail

test("A2: whitespace name + blank email, same job — silent merge?", a2)


# ── A3: days == 0 -> NOT_STUCK ────────────────────────────────────────────────
def a3():
    raw = [{"Candidate Name": "X", "Email": "x@x.com", "Job Title": "Eng",
            "Status": "New Candidate", "Status Date": "2024-03-15", "Hiring Manager": "dana"}]
    with tempfile.TemporaryDirectory() as tmp:
        rows, conflicts, _ = _run(raw, _cfg(tmp))
        ok = rows[0]["outcome"] == Outcome.NOT_STUCK.value
        return ok, f"outcome={rows[0]['outcome']}, days={rows[0].get('days_stuck')}"

test("A3: days=0 (date==run_date) -> NOT_STUCK", a3)


# ── A4: days == limit -> NOT_STUCK ────────────────────────────────────────────
def a4():
    raw = [{"Candidate Name": "X", "Email": "x@x.com", "Job Title": "Eng",
            "Status": "New Candidate", "Status Date": "2024-03-08", "Hiring Manager": "dana"}]
    with tempfile.TemporaryDirectory() as tmp:
        rows, _, _ = _run(raw, _cfg(tmp))
        ok = rows[0]["outcome"] == Outcome.NOT_STUCK.value
        return ok, f"outcome={rows[0]['outcome']}, days={rows[0].get('days_stuck')}"

test("A4: days=7 (==limit) -> NOT_STUCK", a4)


# ── A5: days == limit+1 -> STUCK ──────────────────────────────────────────────
def a5():
    raw = [{"Candidate Name": "X", "Email": "x@x.com", "Job Title": "Eng",
            "Status": "New Candidate", "Status Date": "2024-03-07", "Hiring Manager": "dana"}]
    with tempfile.TemporaryDirectory() as tmp:
        rows, _, _ = _run(raw, _cfg(tmp))
        ok = rows[0]["outcome"] == Outcome.STUCK.value
        return ok, f"outcome={rows[0]['outcome']}, days={rows[0].get('days_stuck')}"

test("A5: days=8 (limit+1) -> STUCK", a5)


# ── A6: same email, two jobs -> 2 rows kept ───────────────────────────────────
def a6():
    raw = [
        {"Candidate Name": "Alice", "Email": "a@x.com", "Job Title": "Engineer",
         "Status": "New Candidate", "Status Date": "2024-03-01", "Hiring Manager": "dana"},
        {"Candidate Name": "Alice", "Email": "a@x.com", "Job Title": "Designer",
         "Status": "New Candidate", "Status Date": "2024-03-01", "Hiring Manager": "dana"},
    ]
    with tempfile.TemporaryDirectory() as tmp:
        rows, _, _ = _run(raw, _cfg(tmp))
        ok = len(rows) == 2
        return ok, f"rows={len(rows)} (expected 2)"

test("A6: same email, different jobs -> 2 rows (no over-dedup)", a6)


# ── A7: Excel with leading all-None row before headers ───────────────────────
def a7():
    import openpyxl
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "t.xlsx")
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append([None] * len(HEADERS))   # leading blank row
        ws.append(HEADERS)                  # real headers on row 2
        ws.append(["Alice", "a@x.com", "Eng", "New Candidate", "2024-03-01", "dana"])
        wb.save(path)
        hdrs, row_iter = _read_csv(path)
        rows = list(row_iter)
        headers_blank = all(h == "" for h in hdrs)
        detail = f"detected_headers={hdrs}, rows={len(rows)}"
        if headers_blank:
            return False, detail + " — DEFECT: all-None row consumed as headers"
        return True, detail + " — OK"

test("A7: Excel leading all-None row -> header detection (D3)", a7)


# ── A8: 12,000 rows — performance + accounting ───────────────────────────────
def a8():
    with tempfile.TemporaryDirectory() as tmp:
        cfg = _cfg(tmp)
        path = os.path.join(tmp, "big.csv")
        statuses = ["New Candidate", "Send Assessment", "Offer Sent"]
        dates    = ["2024-03-01",    "2024-03-08",      "2024-03-10"]
        with open(path, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=HEADERS)
            w.writeheader()
            for i in range(12_000):
                w.writerow({"Candidate Name": f"Cand {i}", "Email": f"c{i}@x.com",
                             "Job Title": "Eng", "Status": statuses[i % 3],
                             "Status Date": dates[i % 3], "Hiring Manager": f"mgr{i % 10}"})
        t0 = time.time()
        hdrs, row_iter = _read_csv(path)
        rows_v, _ = validate(hdrs, row_iter)
        rows_n, _ = normalize(rows_v)
        rows_read = len(rows_n)
        rows_d, conflicts = deduplicate(rows_n)
        rows_c, _ = classify(rows_d, cfg)
        elapsed = time.time() - t0
        ok = (len(rows_c) + len(conflicts)) == rows_read
        return ok, (f"rows_read={rows_read}, after_dedup={len(rows_d)}, "
                    f"conflicts={len(conflicts)}, accounting_ok={ok}, elapsed={elapsed:.2f}s")

test("A8: 12,000 rows — performance + row accounting", a8)


# ── A9: NEEDS_REVIEW row disappears from all output tabs (Bug B1) ─────────────
def a9():
    raw = [{
        "Candidate Name": "Ghost", "Email": "ghost@x.com", "Job Title": "Eng",
        "Status": "Awaiting Approval",  # unknown status -> NEEDS_REVIEW
        "Status Date": "2024-03-01", "Hiring Manager": "dana",
    }]
    with tempfile.TemporaryDirectory() as tmp:
        cfg = _cfg(tmp)
        rows, _ = normalize(raw)
        rows, _ = deduplicate(rows)
        rows, _ = classify(rows, cfg)
        classified_as = rows[0]["outcome"]

        from pipeline.comparator import compare
        from pipeline.models import DataProfile
        from pipeline.writer import write_outputs
        rows, _, _, _ = compare(rows, os.path.join(tmp, "h.json"))
        write_outputs(rows, [], DataProfile(rows_read=1), os.path.join(tmp, "mgr.csv"), tmp)

        import openpyxl
        import glob as _glob
        summary_files = _glob.glob(os.path.join(tmp, "summary_*.xlsx"))
        wb = openpyxl.load_workbook(summary_files[0])
        found_in = [ws.title for ws in wb.worksheets
                    if ws.title not in ("Overview", "Changes This Week")
                    and any(row[0] == "Ghost" for row in ws.iter_rows(min_row=2, values_only=True) if row)]
        wb.close()

        ok = bool(found_in)
        detail = f"outcome={classified_as}, found_in_tabs={found_in or 'NONE'}"
        if not found_in:
            detail += " — DEFECT: NEEDS_REVIEW row absent from all output tabs"
        return ok, detail

test("A9: NEEDS_REVIEW row (unknown status) — appears in any output tab?", a9)


# ── A10: past run_date + date between run_date and today → normalizer silent ──
def a10():
    # run_date=2024-03-15; date=2024-06-01 is PAST today but FUTURE vs run_date
    raw = [{
        "Candidate Name": "X", "Email": "x@x.com", "Job Title": "Eng",
        "Status": "New Candidate", "Status Date": "2024-06-01", "Hiring Manager": "dana",
    }]
    with tempfile.TemporaryDirectory() as tmp:
        cfg = _cfg(tmp)
        rows, norm_warnings = normalize(raw)
        rows, _ = deduplicate(rows)
        rows, _ = classify(rows, cfg)
        future_warned = any(w.message == "status date is in the future" for w in norm_warnings)
        classified_as = rows[0]["outcome"]
        # correct: normalizer doesn't check dates; classifier catches days<0 via run_date
        ok = (not future_warned) and (classified_as == Outcome.NEEDS_REVIEW.value)
        detail = f"normalizer_warned={future_warned}, classified_outcome={classified_as}"
        if ok:
            detail += " — OK: normalizer silent, classifier routes correctly via run_date"
        return ok, detail

test("A10: date between run_date and today — normalizer silent while classifier flags it?", a10)


# ── A11: ambiguous slash date "12/07/2024" — no warning emitted ──────────────
def a11():
    # Both 12 and 7 are ≤ 12 → US=Dec 7, EU=Jul 12; session log says warning was added but it's not
    raw = [{
        "Candidate Name": "X", "Email": "x@x.com", "Job Title": "Eng",
        "Status": "New Candidate", "Status Date": "12/07/2024", "Hiring Manager": "dana",
    }]
    rows, warnings = normalize(raw)
    ambig_warned = any("ambiguous" in (w.message or "").lower() for w in warnings)
    parsed = rows[0].get("status_date")
    ok = ambig_warned
    detail = f"parsed_as={parsed}, ambiguity_warning={ambig_warned}"
    if not ambig_warned:
        detail += " — DEFECT: 12/07/2024 silently parsed as US (Dec 7); session log said fix was added, it wasn't"
    return ok, detail

test("A11: ambiguous date '12/07/2024' — ambiguity warning emitted?", a11)


# ── A12: corrupt history.json — crash vs graceful handling ───────────────────
def a12():
    raw = [{
        "Candidate Name": "X", "Email": "x@x.com", "Job Title": "Eng",
        "Status": "New Candidate", "Status Date": "2024-03-01", "Hiring Manager": "dana",
    }]
    with tempfile.TemporaryDirectory() as tmp:
        cfg = _cfg(tmp)
        rows, _ = normalize(raw)
        rows, _ = deduplicate(rows)
        rows, _ = classify(rows, cfg)
        hist = os.path.join(tmp, "h.json")
        with open(hist, "w") as fh:
            fh.write("{bad json: ]]]")
        from pipeline.comparator import compare
        try:
            compare(rows, hist)
            return True, "handled corrupt JSON gracefully — OK"
        except Exception as e:
            return False, f"DEFECT: uncaught {type(e).__name__}: {e}"

test("A12: corrupt history.json — graceful handling vs crash?", a12)


# ── A13: true future date — double-reported (Warning + NEEDS_REVIEW) ──────────
def a13():
    # 2026-12-20 is future relative to both today (2026-12-12) and run_date (2024-03-15)
    # Normalizer warns; classifier also catches days < 0 → NEEDS_REVIEW: same candidate double-signalled
    raw = [{
        "Candidate Name": "TimeTraveler", "Email": "tt@x.com", "Job Title": "Eng",
        "Status": "New Candidate", "Status Date": "2026-12-20", "Hiring Manager": "dana",
    }]
    with tempfile.TemporaryDirectory() as tmp:
        cfg = _cfg(tmp)
        rows, norm_warnings = normalize(raw)
        rows, _ = deduplicate(rows)
        rows, _ = classify(rows, cfg)
        future_norm_count = sum(1 for w in norm_warnings if w.message == "status date is in the future")
        classified_as = rows[0]["outcome"]
        both_fire = future_norm_count > 0 and classified_as == Outcome.NEEDS_REVIEW.value
        ok = not both_fire  # correct: exactly one signal per candidate
        detail = f"normalizer_future_warnings={future_norm_count}, classified_outcome={classified_as}"
        if both_fire:
            detail += " — DEFECT: same candidate double-reported (normalizer Warning + classifier NEEDS_REVIEW)"
        return ok, detail

test("A13: future date — single signal or double-reported?", a13)


# ── Write report ─────────────────────────────────────────────────────────────
report_path = os.path.join(os.path.dirname(__file__), "..", "adversarial_report.md")
report_path = os.path.normpath(report_path)

with open(report_path, "w", encoding="utf-8") as fh:
    fh.write("# Adversarial Test Report\n\n")
    fh.write(f"Run date: 2026-12-12  \nConfig run_date: 2024-03-15  \nDay limit (new candidate): 7\n\n")
    fh.write("| # | Test | Result | Detail |\n")
    fh.write("|---|------|--------|--------|\n")
    for i, (name, status, detail) in enumerate(results, 1):
        emoji = "✅" if status == "PASS" else ("❌" if status == "FAIL" else "⚠️")
        fh.write(f"| A{i} | {name} | {emoji} {status} | {detail} |\n")
    fh.write("\n## Defects confirmed\n\n")
    fails = [(n, d) for n, s, d in results if s != "PASS"]
    if fails:
        for name, detail in fails:
            fh.write(f"- **{name}**: {detail}\n")
    else:
        fh.write("None — all scenarios passed.\n")
    fh.write("\n## Defects not triggered\n\n")
    passes = [(n, d) for n, s, d in results if s == "PASS"]
    for name, detail in passes:
        fh.write(f"- {name}\n")

print(f"\nReport written to {report_path}")
sys.exit(0 if all(s == "PASS" for _, s, _ in results) else 1)
