#!/usr/bin/env bash
# Demo 2 — 10k performance + latency metrics
# Record with:  cd stuck_candidates
#               asciinema rec ../demo/demo2.cast --command "bash ../demo/demo2_commands.sh"
# Render with:  asciinema play ../demo/demo2.cast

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
echo -e "\e[1;36m# Stuck Candidates Pipeline — Demo 2: Performance & Latency\e[0m"
echo -e "\e[90m# Two 10 000-row files: original column order vs reordered columns\e[0m"
pause 1.5

type_cmd "wc -l data/large_10k.csv data/large_10k_reordered.csv"
pause 1.0

# --- run 1: original ---
echo ""
echo -e "\e[1;36m# Run 1 — original column order\e[0m"
pause 0.8
type_cmd "python stuck_candidates.py data/large_10k.csv --config config/settings.yaml --managers config/managers.csv --out output"
pause 1.2

# --- run 2: reordered ---
echo ""
echo -e "\e[1;36m# Run 2 — reordered columns (tests header normalisation)\e[0m"
pause 0.8
type_cmd "python stuck_candidates.py data/large_10k_reordered.csv --config config/settings.yaml --managers config/managers.csv --out output"
pause 1.2

# --- metrics ---
echo ""
echo -e "\e[1;36m# Measuring wall time, throughput, and peak memory for both files...\e[0m"
pause 0.8
type_cmd "python demo/metrics.py"
pause 2.0

echo ""
echo -e "\e[1;32m# Pipeline handles 10k rows in under 20s on a standard laptop.\e[0m"
pause 2.0
