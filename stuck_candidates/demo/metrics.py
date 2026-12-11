"""Run the pipeline on large_10k.csv and large_10k_reordered.csv and print performance metrics."""
import subprocess, sys, time, tracemalloc, importlib, os
from pathlib import Path

HERE = Path(__file__).parent.parent  # stuck_candidates/

FILES = [
    ("large_10k.csv",           "10 k rows, original order"),
    ("large_10k_reordered.csv", "10 k rows, reordered columns"),
]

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
    rows, _           = validate(headers, row_iter)
    rows, _           = normalize(rows)
    data_profile      = profile(rows)
    rows, _           = deduplicate(rows)
    rows, _           = classify(rows, CONFIG)
    rows, _, last_run, _ = compare(rows, hist)
    write_outputs(rows, [], data_profile, MANAGERS, out_dir, last_run)

    elapsed = time.perf_counter() - t0
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    # clean up tmp output so next run starts fresh
    import shutil
    shutil.rmtree(out_dir, ignore_errors=True)
    if os.path.exists(hist):
        os.remove(hist)

    return {
        "rows":    data_profile.rows_read,
        "elapsed": elapsed,
        "rps":     data_profile.rows_read / elapsed,
        "peak_mb": peak / 1_048_576,
    }


SEP  = "-" * 62
HEAD = f"{'File':<36} {'Rows':>6} {'Time':>7} {'Rows/s':>8} {'Peak MB':>8}"

print(f"\n{SEP}")
print(f"  Stuck Candidates - Performance Metrics")
print(f"{SEP}")
print(f"  {HEAD}")
print(f"{SEP}")

for fname, label in FILES:
    print(f"  Running {label}...", flush=True)
    m = _run(fname)
    print(f"\r  {label:<36} {m['rows']:>6} {m['elapsed']:>6.2f}s {m['rps']:>8,.0f} {m['peak_mb']:>7.1f}M")

print(f"{SEP}\n")
