# How to record the demos

## Prerequisites (one-time)
```bash
# In WSL terminal:
sudo apt install asciinema
```

## Demo 1 — Exercise sample (47 candidates)

```bash
# Open WSL terminal, navigate to the repo
cd /mnt/c/Users/riddh/OneDrive/Desktop/application_system/stuck_candidates

# Record
asciinema rec ../demo/demo1.cast --command "bash ../demo/demo1_commands.sh"

# Play back to verify
asciinema play ../demo/demo1.cast
```

## Demo 2 — 10k performance & latency

```bash
cd /mnt/c/Users/riddh/OneDrive/Desktop/application_system/stuck_candidates

# Record
asciinema rec ../demo/demo2.cast --command "bash ../demo/demo2_commands.sh"

# Play back to verify
asciinema play ../demo/demo2.cast
```

## Convert .cast → GIF (optional)

```bash
# Install svg-term
npm install -g svg-term-cli

# Convert
svg-term --in demo1.cast --out demo1.svg --window
# Then open demo1.svg in a browser and screenshot/export as needed
```

## Notes
- Both scripts use a typewriter effect and colour prompts — looks like a live human session.
- The `.cast` files are the recordings; commit them to the repo after recording.
- Do NOT commit `demo/demo1.cast` or `demo/demo2.cast` before they exist — git will just skip them.
