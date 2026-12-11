# Demo recordings

The `.cast` files are pre-generated — `record_cast.py` runs the real pipeline and
writes valid asciinema v2 files with natural typing timing. No recording software needed.

## Regenerate (if pipeline changes)

```powershell
# from stuck_candidates/
python demo/record_cast.py demo1   # -> demo/demo1.cast  (47-row exercise sample)
python demo/record_cast.py demo2   # -> demo/demo2.cast  (10k performance run)
```

## Play / share

**Option A — asciinema.org (no install)**
Upload `demo1.cast` or `demo2.cast` at https://asciinema.org/~new and share the link.

**Option B — convert to GIF (Windows, no sudo)**
Download `agg.exe` from https://github.com/asciinema/agg/releases (single binary, no install):
```powershell
.\agg.exe demo\demo1.cast demo\demo1.gif
.\agg.exe demo\demo2.cast demo\demo2.gif
```

**Option C — play in WSL (if asciinema available)**
```bash
asciinema play /mnt/c/Users/riddh/OneDrive/Desktop/application_system/stuck_candidates/demo/demo1.cast
```
