import asyncio
import os
from playwright.async_api import async_playwright

ARTIFACT_DIR = r"C:\Users\Iulian\.gemini\antigravity\brain\b10aa25f-b7e2-4f33-8f0c-5ec1eac40f4d"

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            viewport={"width": 1600, "height": 950},
            permissions=["clipboard-read", "clipboard-write"]
        )
        page = await context.new_page()

        await page.goto("http://192.168.1.209:8082", wait_until="networkidle", timeout=30000)
        await page.wait_for_selector(".maplibregl-canvas, .leaflet-container", timeout=15000)
        await page.wait_for_timeout(2000)

        # Select Geothermal UAT 9262
        await page.evaluate("""() => {
            if (window.selectUat) window.selectUat(9262);
        }""")

        await page.wait_for_selector("div[role='dialog'][aria-label='EU Project Dossier']", timeout=10000)

        # Click the Generate Grant Narrative button
        gen_btn = page.locator("button:has-text('Generate Grant Narrative'), button:has-text('Regenerate Grant Narrative'), button:has-text('Generează Cerere MySMIS 2021+')").first
        await gen_btn.click()

        # Wait for draft
        wp_header = page.locator("text=Pachete de Lucru (WP1–WP4)")
        await wp_header.wait_for(timeout=25000)

        # Scroll to Work Packages
        await wp_header.scroll_into_view_if_needed()
        await page.wait_for_timeout(1000)

        screenshot_wp = os.path.join(ARTIFACT_DIR, "screenshot_mysmis_work_packages_and_kpis.png")
        await page.screenshot(path=screenshot_wp)
        print(f"[Playwright] Saved screenshot: {screenshot_wp}")

        await browser.close()

if __name__ == "__main__":
    asyncio.run(main())
