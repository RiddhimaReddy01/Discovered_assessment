#!/usr/bin/env python3
"""CLI entry point: one CSV in, one Excel workbook per manager + summary workbook out."""

import argparse
import json
import os
import sys
from datetime import datetime

from pipeline.classifier import classify
from pipeline.comparator import compare
from pipeline.deduplicator import deduplicate
from pipeline.models import Outcome
from pipeline.normalizer import normalize
from pipeline.profiler import profile
from pipeline.reader import read_csv
from pipeline.validator import validate
from pipeline.writer import write_outputs


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Identify stuck candidates from an ATS CSV export."
    )
    parser.add_argument("csv_file", help="Path to the ATS CSV export")
    parser.add_argument("--config",   default="config/settings.yaml")
    parser.add_argument("--managers", default="config/managers.csv")
    parser.add_argument("--history",  default="data/history.json")
    parser.add_argument("--out",      default="output", help="Output directory for .xlsx files")
    parser.add_argument("--metrics",  action="store_true", help="Show performance metrics after run")
    args = parser.parse_args()

    all_issues = []

    headers, row_iter = read_csv(args.csv_file)

    rows, issues = validate(headers, row_iter)
    all_issues.extend(issues)

    rows, issues = normalize(rows)
    all_issues.extend(issues)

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
        sys.exit(1)

    write_outputs(rows, all_issues, data_profile, args.managers, args.out, last_run_date)

    os.makedirs(os.path.dirname(args.history) or ".", exist_ok=True)
    with open(args.history, "w") as fh:
        json.dump({
            "stuck_keys": [
                {"key": k, "days_stuck": v["days_stuck"], "name": v["name"], "email": v["email"]}
                for k, v in sorted(new_stuck_keys.items())
            ],
            "last_run": datetime.now().strftime("%Y-%m-%d %H:%M"),
        }, fh, indent=2)

    stuck_total = counts[Outcome.STUCK] + counts[Outcome.STUCK_UNASSIGNED]
    print(
        f"Done. {rows_read} rows read -> {stuck_total} stuck candidates. "
        f"Output: {args.out}/"
    )

    if args.metrics:
        import runpy, pathlib
        _argv, sys.argv = sys.argv, [sys.argv[0], args.csv_file]  # only the input file
        try:
            runpy.run_path(str(pathlib.Path(__file__).parent / "metrics.py"),
                           run_name="__main__")
        finally:
            sys.argv = _argv


if __name__ == "__main__":
    main()
