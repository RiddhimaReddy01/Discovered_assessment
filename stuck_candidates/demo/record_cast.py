"""
Generate an asciinema v2 .cast file without installing anything.
Run:  python demo/record_cast.py demo1   -> demo/demo1.cast
      python demo/record_cast.py demo2   -> demo/demo2.cast
Play: asciinema play demo/demo1.cast      (WSL/Linux/Mac)
  or: upload to https://asciinema.org
"""
import json, os, subprocess, sys, time
from pathlib import Path

HERE   = Path(__file__).parent.parent          # stuck_candidates/
PROMPT = "\x1b[1;32mriddhima@demo\x1b[0m:\x1b[1;34m~/stuck_candidates\x1b[0m$ "
WIDTH, HEIGHT = 120, 35


# ── cast builder ──────────────────────────────────────────────────────────────

class Cast:
    def __init__(self, title: str):
        self.title   = title
        self.events  = []
        self._t      = 0.0

    def _emit(self, text: str):
        self.events.append([round(self._t, 4), "o", text])

    def pause(self, secs: float):
        self._t += secs

    def print(self, text: str, delay_after: float = 0.3):
        self._emit(text + "\r\n")
        self._t += delay_after

    def comment(self, text: str, delay_after: float = 1.0):
        self._emit(f"\x1b[90m# {text}\x1b[0m\r\n")
        self._t += delay_after

    def heading(self, text: str, delay_after: float = 1.2):
        self._emit(f"\x1b[1;36m# {text}\x1b[0m\r\n")
        self._t += delay_after

    def type_and_run(self, cmd: str, cwd: str = None, char_delay: float = 0.045):
        """Simulate typing cmd, then actually run it and stream output into cast."""
        # type the prompt
        self._emit(PROMPT)
        # type the command character by character
        for ch in cmd:
            self._emit(ch)
            self._t += char_delay
        self._emit("\r\n")
        self._t += 0.35

        # run the real command
        env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
        proc = subprocess.run(
            cmd, shell=True, capture_output=True, text=True,
            cwd=cwd or str(HERE), env=env
        )
        output = (proc.stdout + proc.stderr).replace("\r\n", "\n").replace("\n", "\r\n")
        if output:
            self._emit(output)
            # time proportional to output length so it doesn't feel instant
            self._t += min(len(output) * 0.0008, 2.0)
        self._t += 0.3

    def blank(self):
        self._emit("\r\n")
        self._t += 0.1

    def save(self, path: Path):
        header = {
            "version": 2, "width": WIDTH, "height": HEIGHT,
            "timestamp": int(time.time()), "title": self.title,
        }
        with open(path, "w", encoding="utf-8") as f:
            f.write(json.dumps(header) + "\n")
            for event in self.events:
                f.write(json.dumps(event) + "\n")
        print(f"saved -> {path}  ({len(self.events)} events)")


# ── demo scripts ──────────────────────────────────────────────────────────────

def make_demo1():
    c = Cast("Stuck Candidates — Demo 1: Exercise Sample")
    c.pause(0.6)
    c.heading("Stuck Candidates Pipeline — Demo 1: Exercise Sample Data")
    c.comment("47 real candidates from the ATS export, run through the full pipeline")
    c.blank()

    c.heading("Input file", 0.6)
    c.type_and_run("ls -lh data/exercise_sample.csv")
    c.pause(0.8)
    c.type_and_run("head -3 data/exercise_sample.csv")
    c.pause(1.2)

    c.heading("Running the pipeline...")
    c.type_and_run(
        "python stuck_candidates.py data/exercise_sample.csv "
        "--config config/settings.yaml "
        "--managers config/managers.csv "
        "--out output"
    )
    c.pause(1.0)

    c.heading("Output files generated")
    c.type_and_run("ls -lh output/")
    c.pause(1.5)

    c._emit("\x1b[1;32m# Done. Open output/summary.xlsx to see the per-manager breakdown.\x1b[0m\r\n")
    c.pause(2.0)
    return c


def make_demo2():
    c = Cast("Stuck Candidates — Demo 2: 10k Performance & Latency")
    c.pause(0.6)
    c.heading("Stuck Candidates Pipeline — Demo 2: Performance & Latency")
    c.comment("Two 10 000-row files: original column order vs reordered columns")
    c.blank()

    c.type_and_run("wc -l data/large_10k.csv data/large_10k_reordered.csv")
    c.pause(1.0)

    c.heading("Run 1 — original column order")
    c.type_and_run(
        "python stuck_candidates.py data/large_10k.csv "
        "--config config/settings.yaml "
        "--managers config/managers.csv "
        "--out output"
    )
    c.pause(1.2)

    c.heading("Run 2 — reordered columns (tests header normalisation)")
    c.type_and_run(
        "python stuck_candidates.py data/large_10k_reordered.csv "
        "--config config/settings.yaml "
        "--managers config/managers.csv "
        "--out output"
    )
    c.pause(1.2)

    c.heading("Timing, throughput and peak memory for both files...")
    c.type_and_run("python demo/metrics.py")
    c.pause(2.0)

    c._emit("\x1b[1;32m# Pipeline handles 10k rows in under 20s on a standard laptop.\x1b[0m\r\n")
    c.pause(2.0)
    return c


# ── main ──────────────────────────────────────────────────────────────────────

DEMOS = {"demo1": make_demo1, "demo2": make_demo2}

if len(sys.argv) != 2 or sys.argv[1] not in DEMOS:
    print(f"Usage: python demo/record_cast.py [{'|'.join(DEMOS)}]")
    sys.exit(1)

target = sys.argv[1]
out    = HERE / "demo" / f"{target}.cast"
print(f"Building {target} cast (running real pipeline)...")
cast = DEMOS[target]()
cast.save(out)
