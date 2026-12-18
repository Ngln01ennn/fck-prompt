"""Render assets/banner.png (1500x600 CSS at 2x = 3000x1200) from banner.html with headless Chrome."""
import pathlib
from playwright.sync_api import sync_playwright

here = pathlib.Path(__file__).resolve().parent
with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome")
    page = browser.new_page(viewport={"width": 1500, "height": 600}, device_scale_factor=2)
    page.goto((here / "banner.html").as_uri(), wait_until="networkidle")
    page.wait_for_selector("body[data-ready='1']")
    page.wait_for_timeout(200)
    clipped = page.evaluate("""() => [...document.querySelectorAll('.page *')].filter(e => e.children.length === 0 && e.textContent.trim()
        && (e.scrollWidth > e.clientWidth + 1 || e.getBoundingClientRect().right > 1500 || e.getBoundingClientRect().bottom > 600)).map(e => e.textContent.trim().slice(0, 30))""")
    print("clipped/outside:", clipped)
    page.screenshot(path=str(here.parent / "banner.png"))
    browser.close()
