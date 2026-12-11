# Stuck Candidates

Stuck Candidates is a local Python CLI that reads an applicant tracking system export and produces an Excel report of applications that have exceeded their time limit in the current hiring stage.

## Run the sample

Install Python 3.10 or newer. From the repository root, run these commands in PowerShell:

```powershell
cd stuck_candidates
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -X utf8 stuck_candidates.py tests/fixtures/sample_clean.csv --out output/sample --history data/sample-history.json
```

Open `stuck_candidates/output/sample/summary.xlsx` from the repository root. The sample uses its own history file so it doesn’t affect your weekly comparison. On macOS or Linux, use `python3` to create the environment and `./.venv/bin/python` for the install and run commands.

## Run a weekly export

From the `stuck_candidates` directory, run the following command with the path to your export:

```powershell
.\.venv\Scripts\python.exe -X utf8 stuck_candidates.py "C:\path\to\weekly-export.csv"
```

The tool accepts UTF-8 CSV files and `.xlsx` files. For `.xlsx` files, it reads the active worksheet. The first row must contain these headers in any order: `Candidate Name`, `Email`, `Job Title`, `Status`, `Status Date`, and `Hiring Manager`.

The run writes `output/summary.xlsx`, with tabs for managers who have stuck candidates, candidates without an assigned manager, records that need review, changes since the previous run, and import details. Close the workbook in Excel before running again because the CLI overwrites it. The CLI also updates `data/history.json` after writing the workbook. Reuse the same history path each week to compare against the previous run, or use a fresh path to start a new history.

All default paths are relative to the directory you run the command from. Override them as needed:

| Option | Default | Purpose |
| --- | --- | --- |
| `--config` | `config/settings.yaml` | Stage day limits, terminal statuses, and the date used to calculate candidate age. Set `run_date: auto` to use the current date or enter `YYYY-MM-DD` for a historical calculation. A candidate is stuck once their age exceeds the stage limit. |
| `--managers` | `config/managers.csv` | Manager directory with `normalized_name`, `display_name`, and `email` columns. |
| `--history` | `data/history.json` | Snapshot for comparison with the previous run. |
| `--out` | `output` | Directory for `summary.xlsx`. |

See the [product understanding](product_understanding.md) for the definition of done, data-cleaning decisions, and questions asked before building. See the [high-level design](docs/HLD.md) and [architecture decision records](docs/adr/README.md) for the design background. Raw agent session logs are in [session_logs/](session_logs/).
