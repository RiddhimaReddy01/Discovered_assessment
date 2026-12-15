#!/usr/bin/env python3
"""CLI entry point: one CSV in, one Excel workbook per manager + summary workbook out."""

import argparse
import json
import os
import sys
from datetime import datetime

try:
    from dotenv import load_dotenv
    load_dotenv(override=False)
except ImportError:
    pass

from pipeline.classifier import classify
from pipeline.comparator import compare
from pipeline.deduplicator import deduplicate
from pipeline.models import Outcome
from pipeline.normalizer import normalize
from pipeline.profiler import profile
from pipeline.reader import read_csv
from pipeline.validator import validate
from pipeline.writer import write_outputs, _load_managers


def _cmd_assign(argv) -> None:
    parser = argparse.ArgumentParser(description="Assign unassigned candidates to hiring managers.")
    parser.add_argument("--out",         default="output",               help="Directory containing unassigned.csv")
    parser.add_argument("--managers",    default="config/managers.csv")
    parser.add_argument("--assignments", default="config/assignments.csv")
    args = parser.parse_args(argv)

    unassigned_csv = os.path.join(args.out, "unassigned.csv")
    if not os.path.exists(unassigned_csv):
        print(f"No unassigned candidates found. Run the tool first to generate {unassigned_csv}.")
        return

    import csv as _csv
    with open(unassigned_csv, newline="", encoding="utf-8-sig") as fh:
        rows = list(_csv.DictReader(fh))

    if not rows:
        print("No unassigned candidates to assign.")
        return

    managers = _load_managers(args.managers)
    if not managers:
        print(f"No managers found in {args.managers}.")
        return

    manager_list = sorted(
        [(k, v) for k, v in managers.items() if v.get("role", "hiring_manager") == "hiring_manager"],
        key=lambda x: x[1]["display_name"],
    )
    if not manager_list:
        print("No hiring managers found (check the 'role' column in managers.csv).")
        return

    by_job: dict = {}
    for row in rows:
        job = row.get("Job Title", "").strip() or "Unknown Job"
        by_job.setdefault(job, []).append(row)

    new_assignments = []
    print(f"\n{len(by_job)} unassigned job(s) found.\n")

    for job, job_rows in by_job.items():
        print(f"  Job: {job} ({len(job_rows)} candidate(s))")
        for r in job_rows:
            print(f"    - {r.get('Candidate Name', '—')}  ({r.get('days_stuck', '?')} days)")
        print()
        for i, (_, info) in enumerate(manager_list, 1):
            print(f"    {i}. {info['display_name']}")
        print(f"    0. Skip\n")

        while True:
            choice = input("  Assign to > ").strip()
            if choice == "0":
                print()
                break
            if choice.isdigit() and 1 <= int(choice) <= len(manager_list):
                manager_norm, manager_info = manager_list[int(choice) - 1]
                for r in job_rows:
                    new_assignments.append({
                        "email_norm": r.get("email_norm", ""),
                        "job_norm":   r.get("job_norm", ""),
                        "manager_norm": manager_norm,
                    })
                print(f"  → Assigned to {manager_info['display_name']}\n")
                break
            print("  Invalid choice, try again.")

    if not new_assignments:
        print("No assignments made.")
        return

    file_exists = os.path.exists(args.assignments)
    os.makedirs(os.path.dirname(args.assignments) or ".", exist_ok=True)

    # Load existing keys so we never append a duplicate (email_norm, job_norm)
    existing_keys: set = set()
    if file_exists:
        with open(args.assignments, newline="", encoding="utf-8-sig") as _fh:
            for _r in _csv.DictReader(_fh):
                existing_keys.add((_r["email_norm"], _r["job_norm"]))

    to_write = [a for a in new_assignments if (a["email_norm"], a["job_norm"]) not in existing_keys]
    if not to_write:
        print("All assignments already exist — nothing new to write.")
        return

    with open(args.assignments, "a", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=["email_norm", "job_norm", "manager_norm"])
        if not file_exists:
            w.writeheader()
        w.writerows(to_write)

    print(f"{len(to_write)} assignment(s) saved to {args.assignments}.")
    print("Re-run the tool with the same export to send hiring manager emails.")


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == "assign":
        _cmd_assign(sys.argv[2:])
        return

    parser = argparse.ArgumentParser(
        description="Identify stuck candidates from an ATS CSV export."
    )
    parser.add_argument("csv_file", help="Path to the ATS CSV export")
    parser.add_argument("--config",   default="config/settings.yaml")
    parser.add_argument("--managers", default="config/managers.csv")
    parser.add_argument("--history",  default="data/history.json")
    parser.add_argument("--out",      default="output", help="Output directory for .xlsx files")
    parser.add_argument("--assignments", default="config/assignments.csv")
    parser.add_argument("--eml-dir",  default=None, help="Write emails as .eml files to this directory instead of sending via SMTP")
    parser.add_argument("--no-email", action="store_true", help="Skip email step entirely — only generate workbooks")
    parser.add_argument("--metrics",  action="store_true", help="Show performance metrics after run")
    args = parser.parse_args()

    try:
        all_issues = []

        headers, row_iter = read_csv(args.csv_file)

        rows, issues = validate(headers, row_iter)
        all_issues.extend(issues)

        rows, issues = normalize(rows)
        all_issues.extend(issues)

        _dated = [r["status_date"] for r in rows if r.get("status_date")]
        if _dated:
            _max_date = datetime.strptime(max(_dated), "%Y-%m-%d").date()
            _age = (datetime.now().date() - _max_date).days
            if _age > 7:
                print(
                    f"\033[33mWarning: newest status date is {_max_date} "
                    f"({_age} days ago) — "
                    f"check this is this week's export.\033[0m"
                )

        data_profile = profile(rows)
        rows_read = data_profile.rows_read

        rows, conflicts = deduplicate(rows)
        merged_duplicates = len(conflicts)
        all_issues.extend(conflicts)

        rows, issues = classify(rows, args.config)
        all_issues.extend(issues)

        rows, issues, last_run_date, new_stuck_keys = compare(rows, args.history)
        all_issues.extend(issues)

        # Row accounting invariant — stop before writing if numbers diverge
        counts = {o: 0 for o in Outcome}
        for row in rows:
            counts[Outcome(row["outcome"])] += 1

        total_accounted = (
            counts[Outcome.STUCK]
            + counts[Outcome.STUCK_UNASSIGNED]
            + counts[Outcome.AGE_UNKNOWN]
            + counts[Outcome.NOT_STUCK]
            + counts[Outcome.FINISHED]
            + counts[Outcome.NEEDS_REVIEW]
            + merged_duplicates
        )

        if total_accounted != rows_read:
            print(
                f"ERROR: Row accounting mismatch — read {rows_read}, accounted for {total_accounted}.\n"
                f"  stuck={counts[Outcome.STUCK]}, stuck_unassigned={counts[Outcome.STUCK_UNASSIGNED]}, "
                f"age_unknown={counts[Outcome.AGE_UNKNOWN]}, not_stuck={counts[Outcome.NOT_STUCK]}, "
                f"finished={counts[Outcome.FINISHED]}, needs_review={counts[Outcome.NEEDS_REVIEW]}, "
                f"merged_duplicates={merged_duplicates}",
                file=sys.stderr,
            )
            sys.exit(2)

        _result = write_outputs(rows, all_issues, data_profile, args.managers, args.out, last_run_date, args.assignments)

        os.makedirs(os.path.dirname(args.history) or ".", exist_ok=True)
        with open(args.history, "w") as fh:
            json.dump({
                "stuck_keys": [
                    {"key": k, "days_stuck": v["days_stuck"], "name": v["name"], "email": v["email"]}
                    for k, v in sorted(new_stuck_keys.items())
                ],
                "last_run": datetime.now().strftime("%Y-%m-%d %H:%M"),
            }, fh, indent=2)

        from pipeline.emailer import send_emails as _send_emails
        _mgr_files = {k: v for k, v in _result.items() if not k.startswith("_") and v}
        _office_files = [v for k in ("_assignments_needed", "_changes_this_week") if (v := _result.get(k))]
        _email_result = None
        if not args.no_email:
            try:
                _email_result = _send_emails(_mgr_files, _load_managers(args.managers), _office_files,
                                             datetime.now().strftime("%d %b %Y"), eml_dir=args.eml_dir,
                                             manager_counts=_result.get("_manager_counts", {}),
                                             office_counts=_result.get("_office_counts", {}))
            except (RuntimeError, EnvironmentError, OSError) as _e:
                print(f"Warning: email send skipped — {_e}")

        stuck_total = counts[Outcome.STUCK] + counts[Outcome.STUCK_UNASSIGNED]
        _mgr_workbooks = len(_mgr_files)
        _manual = _result.get("_office_counts", {}).get("unassigned", 0)

        print(
            f"Done. {rows_read} rows read -> {stuck_total} stuck candidates. "
            f"Output: {args.out}/"
        )
        print(f"  Workbooks generated: {_mgr_workbooks} manager workbook(s)")
        if _email_result:
            _rcpts = ", ".join(_email_result.get("recipients", [])) or "none"
            if _email_result.get("staged"):
                print(f"  Email drafts created: {_email_result['sent']} ({_rcpts}) — no emails sent")
            else:
                print(f"  Emails sent: {_email_result['sent']} ({_rcpts})")
            if _email_result.get("failed", 0):
                _failed_r = ", ".join(_email_result.get("failed_recipients", []))
                print(f"  Emails failed: {_email_result['failed']} ({_failed_r}) — retry after fixing SMTP config")
        if _manual:
            print(f"  Candidates needing manual intervention: {_manual} — run 'assign' sub-command")

        if args.metrics:
            import runpy, pathlib
            _argv, sys.argv = sys.argv, [sys.argv[0], args.csv_file]  # only the input file
            try:
                runpy.run_path(str(pathlib.Path(__file__).parent / "metrics.py"),
                               run_name="__main__")
            finally:
                sys.argv = _argv

        _has_issues = (
            bool(all_issues)
            or counts[Outcome.STUCK_UNASSIGNED] > 0
            or bool(_email_result and _email_result.get("failed", 0))
        )
        sys.exit(1 if _has_issues else 0)
    except SystemExit:
        raise
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
