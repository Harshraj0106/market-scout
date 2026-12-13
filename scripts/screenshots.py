"""Capture the README screenshots by driving the running web UI through a full run.

    # terminal 1: uv run uvicorn scout.api.app:app --port 8000
    # terminal 2: cd web && npm run dev
    uv run --with playwright python scripts/screenshots.py      # needs a Chromium (playwright install chromium)

Uses "Engineer" / "Texas" so both pauses appear. Saves PNGs to docs/screenshots/."""

import argparse
import asyncio
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]

# Answer whatever the model asks, by keyword.
ANSWERS = [(("engineer", "kind", "type", "discipline"), "Software engineering"),
           (("city", "state", "texas", "area", "where", "location"), "All of Texas"),
           (("senior", "level", "experience"), "All levels")]


def answer_for(q: str) -> str:
    q = q.lower()
    return next((a for keys, a in ANSWERS if any(k in q for k in keys)), "No preference")


async def main(url: str, out: Path, chrome: str | None):
    out.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as p:
        browser = await p.chromium.launch(**({"executable_path": chrome} if chrome else {}))
        pg = await browser.new_page(viewport={"width": 1280, "height": 860}, device_scale_factor=2)
        await pg.goto(url)
        await pg.wait_for_selector("#role")
        await pg.fill("#role", "Engineer")
        await pg.fill("#location", "Texas")
        await pg.screenshot(path=out / "01-request.png")

        await pg.click("button[type=submit]")
        await pg.wait_for_selector("#q0", timeout=60_000)
        for i, label in enumerate(await pg.locator("form label[for^=q]").all_text_contents()):
            await pg.fill(f"#q{i}", answer_for(label))
        await pg.screenshot(path=out / "02-clarify.png")

        await pg.click("text=Continue with these answers")
        await pg.wait_for_selector("text=Run this plan", timeout=60_000)
        await pg.screenshot(path=out / "03-plan-approval.png")

        await pg.click("text=Run this plan")
        await pg.wait_for_selector("text=Working on it", timeout=10_000)
        await pg.wait_for_timeout(2500)
        await pg.screenshot(path=out / "04-progress.png")

        await pg.wait_for_selector("text=What the postings show", timeout=300_000)
        await pg.wait_for_timeout(600)
        await pg.evaluate("window.scrollTo(0, 0)")
        await pg.screenshot(path=out / "05-brief.png")

        insights = pg.locator("section[aria-labelledby=insights]")
        await insights.locator("summary").first.click()
        await insights.screenshot(path=out / "06-insights.png")

        notes = pg.locator("section[aria-labelledby=notes]")
        for title in ("Questions asked", "Searches run"):
            await notes.locator(f"summary:has-text('{title}')").click()
        await notes.screenshot(path=out / "07-run-notes.png")

        await pg.set_viewport_size({"width": 390, "height": 844})
        await pg.wait_for_timeout(400)
        await pg.evaluate("window.scrollTo(0, 0)")
        await pg.screenshot(path=out / "08-mobile.png")
        await browser.close()
    print(f"saved to {out}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:5173/")
    ap.add_argument("--out", type=Path, default=ROOT / "docs" / "screenshots")
    ap.add_argument("--chrome", help="path to a Chrome/Chromium binary, if Playwright's isn't installed")
    a = ap.parse_args()
    asyncio.run(main(a.url, a.out, a.chrome))
