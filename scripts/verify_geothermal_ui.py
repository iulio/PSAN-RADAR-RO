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

        print("Navigating to http://192.168.1.209:8082 ...")
        await page.goto("http://192.168.1.209:8082", wait_until="networkidle", timeout=60000)

        # Wait for national count to be ready
        await page.wait_for_selector("text=3.181 UAT-uri", timeout=45000)
        print("National data loaded.")

        # Give MapLibre a second to settle tiles
        await asyncio.sleep(2)

        # 1. Screenshot initial view with Geotermal button
        shot1 = ARTIFACT_DIR / "screenshot_geothermal_map_overview.png"
        await page.screenshot(path=str(shot1))
        print(f"Captured: {shot1}")

        # 2. Click Geotermal filter button
        geo_btn = page.locator("button:has-text('Geotermal')").first
        await geo_btn.click()
        print("Clicked Geotermal filter.")
        await asyncio.sleep(2)

        # Check badge text has 62
        counter = page.locator("span:has-text('/ 3.181 UAT-uri')")
        print("Counter text:", await counter.text_content())

        shot2 = ARTIFACT_DIR / "screenshot_geothermal_filter_active.png"
        await page.screenshot(path=str(shot2))
        print(f"Captured: {shot2}")

        # 3. Open dossier for SIRUTA 9262 (Municipiul Arad)
        # Select county Arad
        county_select = page.locator("select[aria-label='County Filter']")
        await county_select.select_option("Arad")
        await asyncio.sleep(2)

        # Click on the map container
        box = await page.locator("div[aria-label='Map of Romanian UATs']").bounding_box()
        if box:
            # Click near center of the Arad view
            await page.mouse.click(box["x"] + box["width"] * 0.48, box["y"] + box["height"] * 0.52)
            await asyncio.sleep(2)

        # Check if dossier opened
        try:
            await page.wait_for_selector("text=EU Project Dossier", timeout=4000)
            print("Dossier panel opened!")
        except Exception:
            print("Trying another click coordinate...")
            if box:
                await page.mouse.click(box["x"] + box["width"] * 0.5, box["y"] + box["height"] * 0.5)
                await asyncio.sleep(2)

        # Also wait for geothermal badge in dossier if visible
        try:
            await page.wait_for_selector("text=Zăcământ Geotermal ANRM Activ", timeout=5000)
            print("Geothermal badge found in Dossier!")
        except Exception as e:
            print("Geothermal badge check:", e)

        shot3 = ARTIFACT_DIR / "screenshot_geothermal_dossier_panel.png"
        await page.screenshot(path=str(shot3))
        print(f"Captured: {shot3}")

        await browser.close()

if __name__ == "__main__":
    asyncio.run(run())
