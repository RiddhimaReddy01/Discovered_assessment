"""Record terminal_replay.html as an mp4 using Playwright."""
from pathlib import Path
from playwright.sync_api import sync_playwright

HTML = Path(__file__).parent / "terminal_replay.html"
OUT  = Path(__file__).parent / "test_run_recording.mp4"

with sync_playwright() as p:
    browser = p.chromium.launch()
    ctx = browser.new_context(
        viewport={"width": 900, "height": 480},
        record_video_dir=str(OUT.parent),
        record_video_size={"width": 900, "height": 480},
    )
    page = ctx.new_page()
    page.goto(HTML.as_uri())

    # wait until the animation signals completion (title flips to "DONE")
    page.wait_for_function("document.title === 'DONE'", timeout=35_000)
    page.wait_for_timeout(1500)   # hold on the final frame

    ctx.close()
    browser.close()

# Playwright names the file with a random id; rename to our target
videos = list(OUT.parent.glob("*.webm"))
if videos:
    videos[0].rename(OUT.with_suffix(".webm"))
    final = OUT.with_suffix(".webm")
else:
    final = OUT

print(f"saved -> {final}")
