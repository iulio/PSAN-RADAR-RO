import asyncio
import sys
from pathlib import Path
from playwright.async_api import async_playwright

sys.stdout.reconfigure(encoding="utf-8")

ARTIFACT_DIR = Path(r"C:\Users\Iulian\.gemini\antigravity\brain\b10aa25f-b7e2-4f33-8f0c-5ec1eac40f4d")

async def run():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(viewport={"width": 1600, "height": 950})
        page = await context.new_page()

        await page.goto("http://192.168.1.209:8082", wait_until="networkidle", timeout=60000)
        await page.wait_for_selector("text=3.181 UAT-uri", timeout=45000)

        # Switch to Satellite
        await page.locator("button:has-text('Satellite')").click()
        await asyncio.sleep(1)

        # Click Geotermal filter
        await page.locator("button:has-text('Geotermal')").first.click()
        await asyncio.sleep(1)

        # Click Arad
        click_res = await page.evaluate("""() => {
            const el = document.querySelector('[data-uat-count]');
            const map = el?._maplibre_map;
            const pt = map.project([21.3123, 46.1866]);
            const canvas = map.getCanvas();
            const rect = canvas.getBoundingClientRect();
            return { x: rect.left + pt.x, y: rect.top + pt.y };
        }""")
        if isinstance(click_res, dict):
            await page.mouse.click(click_res["x"], click_res["y"])
            await asyncio.sleep(2)

        await page.wait_for_selector("text=EU Project Dossier", timeout=8000)

        # Scroll sidebar down to the EU funding lines section
        sidebar = page.locator(".drawer.sidebar")
        await sidebar.evaluate("el => el.scrollTop = 1600")
        await asyncio.sleep(1)

        shot = ARTIFACT_DIR / "screenshot_geothermal_funding_matrix.png"
        await page.screenshot(path=str(shot))
        print(f"Captured: {shot}")

        await browser.close()

if __name__ == "__main__":
    asyncio.run(run())
