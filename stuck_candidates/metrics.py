"""Run the pipeline on large_10k.csv and large_10k_reordered.csv and print performance metrics."""
import subprocess, sys, time, tracemalloc, importlib, os
from pathlib import Path

HERE = Path(__file__).parent  # stuck_candidates/

DEFAULT_FILES = [
    ("Given_data.xlsx", "47 rows, given data"),
    ("large_10k.csv",   "10 k rows, scale test"),
]

FILES = [(Path(f).name, Path(f).name) for f in sys.argv[1:]] or DEFAULT_FILES

CONFIG   = str(HERE / "config" / "settings.yaml")
MANAGERS = str(HERE / "config" / "managers.csv")


def _run(csv_name: str) -> dict:
    csv_path = str(HERE / "data" / csv_name)
    out_dir  = str(HERE / "output" / "perf_tmp")
    hist     = str(HERE / "data" / "perf_history.json")

    # Import pipeline modules directly so tracemalloc covers them
    sys.path.insert(0, str(HERE))
    from pipeline.reader     import read_csv
    from pipeline.validator  import validate
    from pipeline.normalizer import normalize
    from pipeline.profiler   import profile
    from pipeline.deduplicator import deduplicate
    from pipeline.classifier import classify
    from pipeline.comparator import compare
    from pipeline.writer     import write_outputs

    tracemalloc.start()
    t0 = time.perf_counter()

    headers, row_iter = read_csv(csv_path)
    rows, issues      = validate(headers, row_iter)
    rows, w           = normalize(rows);   issues += w
    data_profile      = profile(rows)
    rows, w           = deduplicate(rows); issues += w
    rows, w           = classify(rows, CONFIG); issues += w
    rows, w, last_run, _ = compare(rows, hist); issues += w
    write_outputs(rows, issues, data_profile, MANAGERS, out_dir, last_run)

    elapsed = time.perf_counter() - t0
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    stuck = sum(1 for r in rows if r.get("outcome") in ("stuck", "stuck_unassigned"))

    import shutil
    shutil.rmtree(out_dir, ignore_errors=True)
    if os.path.exists(hist):
        os.remove(hist)

    return {
        "rows":    data_profile.rows_read,
        "stuck":   stuck,
        "issues":  len(issues),
        "elapsed": elapsed,
        "rps":     data_profile.rows_read / elapsed,
        "peak_mb": peak / 1_048_576,
    }


SEP  = "-" * 82
HEAD = f"{'File':<30} {'Rows Read':>10} {'Stuck':>6} {'Issues Found':>13} {'Time (s)':>9} {'Rows/sec':>9} {'Mem (MB)':>9}"

print(f"\n{SEP}")
print(f"  Stuck Candidates - Metrics")
print(f"{SEP}")
print(f"  {HEAD}")
print(f"{SEP}")

for fname, label in FILES:
    print(f"  Running {label}...", flush=True)
    m = _run(fname)
    print(f"\r  {label:<30} {m['rows']:>10} {m['stuck']:>6} {m['issues']:>13} {m['elapsed']:>9.2f} {m['rps']:>9,.0f} {m['peak_mb']:>8.1f}")

print(f"{SEP}\n")
