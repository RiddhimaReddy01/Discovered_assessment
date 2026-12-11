#!/usr/bin/env bash
# Demo 1 — Exercise sample (47 candidates)
# Record with:  cd stuck_candidates
#               asciinema rec ../demo/demo1.cast --command "bash ../demo/demo1_commands.sh"
# Render with:  asciinema play ../demo/demo1.cast

REPO="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO"

# --- helpers ---
PROMPT="\e[1;32mriddhima@demo\e[0m:\e[1;34m~/stuck_candidates\e[0m$ "

type_cmd() {
    echo -en "$PROMPT"
    local cmd="$1"
    for ((i=0; i<${#cmd}; i++)); do
        printf '%s' "${cmd:$i:1}"
        sleep 0.045
    done
    echo
    sleep 0.4
    eval "$cmd"
}

pause() { sleep "${1:-1.2}"; }

clear
pause 0.8

# --- intro ---
echo -e "\e[1;36m# Stuck Candidates Pipeline — Demo 1: Exercise Sample Data\e[0m"
echo -e "\e[90m# 47 real candidates from the ATS export, run through the full pipeline\e[0m"
pause 1.5

# show the input file
type_cmd "ls -lh data/exercise_sample.csv"
pause 1.0

# peek at the headers
type_cmd "head -3 data/exercise_sample.csv"
pause 1.5

echo ""
echo -e "\e[1;36m# Running the pipeline...\e[0m"
pause 1.0

type_cmd "python stuck_candidates.py data/exercise_sample.csv --config config/settings.yaml --managers config/managers.csv --out output"
pause 1.5

# show output
echo ""
echo -e "\e[1;36m# Output files generated:\e[0m"
pause 0.6
type_cmd "ls -lh output/"
pause 1.0

echo ""
echo -e "\e[1;32m# Done. Open output/summary.xlsx to see the per-manager breakdown.\e[0m"
pause 2.0
