"""Record a demo of the running Streamlit app in a visible browser.

Usage: python record_demo.py <folder for the raw .webm>
The app must already be running at http://localhost:8501.
"""
import sys
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

URL = "http://localhost:8501"
QUESTION = "How many days of leave do new joiners get?"
PDFS = [Path.home() / "Downloads" / n for n in ("policy.pdf", "handbook.pdf", "faq.pdf")]
SIZE = {"width": 1280, "height": 720}

out_dir = Path(sys.argv[1])
out_dir.mkdir(parents=True, exist_ok=True)


def wait_for(page, target, what, timeout=90):
    """Wait for target, but stop early if the app shows an error."""
    error = page.locator('[data-testid="stException"], [data-testid="stAlertContentError"]')
    end = time.time() + timeout
    while time.time() < end:
        if target.count() and target.first.is_visible():
            print(f"{time.time() - start:5.1f}s  {what}")
            return
        if error.count():
            raise RuntimeError(f"App error: {error.first.inner_text()[:600]}")
        page.wait_for_timeout(250)
    raise TimeoutError(f"Timed out waiting for: {what}")


def scroll(page, total, step=40):
    """Scroll smoothly; a positive total goes down."""
    for _ in range(abs(total) // step):
        page.mouse.wheel(0, step if total > 0 else -step)
        page.wait_for_timeout(60)


with sync_playwright() as p:
    browser = p.chromium.launch(headless=False)
    context = browser.new_context(
        viewport=SIZE, record_video_dir=str(out_dir), record_video_size=SIZE
    )
    page = context.new_page()
    start = time.time()
    try:
        page.goto(URL)
        wait_for(page, page.get_by_text("Ask questions across your PDFs"), "app open")
        page.locator('input[type="file"]').wait_for(state="attached")
        page.mouse.move(SIZE["width"] / 2, 400)
        page.wait_for_timeout(2500)

        page.locator('input[type="file"]').set_input_files(PDFS)
        wait_for(page, page.get_by_text("Indexed 5 chunks"), "PDFs indexed")
        page.wait_for_timeout(2500)

        box = page.get_by_label("Ask a question")
        box.scroll_into_view_if_needed()
        box.click()
        box.press_sequentially(QUESTION, delay=70)
        expect(box).to_have_value(QUESTION)
        page.wait_for_timeout(700)
        box.press("Enter")
        print(f"{time.time() - start:5.1f}s  question sent")

        sources = page.get_by_text("Sources: ")
        wait_for(page, sources, "answer and sources shown", timeout=90)
        page.wait_for_timeout(1500)
        page.mouse.move(SIZE["width"] / 2, 400)
        scroll(page, 400)
        sources.first.scroll_into_view_if_needed()
        page.wait_for_timeout(5000)

        page.get_by_text("Show the retrieved chunks").click()
        page.wait_for_timeout(1500)
        page.mouse.move(SIZE["width"] / 2, 400)
        scroll(page, 480, step=20)
        page.wait_for_timeout(3000)
        print(f"{time.time() - start:5.1f}s  done")
        print("SOURCES:", sources.first.inner_text())
        print("PAGE TEXT:\n" + page.locator('[data-testid="stMain"]').inner_text())
    finally:
        context.close()  # the video file is complete only after this
        print("VIDEO:", page.video.path())
        browser.close()
