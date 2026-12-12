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

        print("[Playwright] Navigating to http://192.168.1.209:8082...")
        await page.goto("http://192.168.1.209:8082", wait_until="networkidle", timeout=30000)

        # Wait for map canvas to be fully ready
        await page.wait_for_selector(".maplibregl-canvas, .leaflet-container", timeout=15000)
        print("[Playwright] Map canvas loaded.")
        await page.wait_for_timeout(2000)

        # Select Geothermal UAT 9262 (Arad) directly via window.selectUat
        print("[Playwright] Selecting Geothermal UAT 9262...")
        await page.evaluate("""() => {
            if (window.selectUat) {
                window.selectUat(9262);
            }
        }""")

        # Wait for drawer
        await page.wait_for_selector("div[role='dialog'][aria-label='EU Project Dossier']", timeout=10000)
        print("[Playwright] Dossier drawer is open!")

        # Wait for Studio Concepte & Idei de Proiect to load
        studio = page.locator("text=Studio Concepte & Idei de Proiect")
        await studio.wait_for(timeout=10000)
        print("[Playwright] Studio Concepte & Idei de Proiect is visible!")

        # Scroll directly to the studio card
        await studio.scroll_into_view_if_needed()
        await page.wait_for_timeout(1000)

        screenshot1 = os.path.join(ARTIFACT_DIR, "screenshot_idea_selection_studio.png")
        await page.screenshot(path=screenshot1)
        print(f"[Playwright] Saved screenshot 1: {screenshot1}")

        # Click the Generate Grant Narrative button
        gen_btn = page.locator("button:has-text('Generate Grant Narrative'), button:has-text('Regenerate Grant Narrative'), button:has-text('Generează Cerere MySMIS 2021+')").first
        print("[Playwright] Clicking Generate Grant Narrative button...")
        await gen_btn.click()

        # Wait for the draft to appear
        draft = page.locator("text=Grant application draft")
        await draft.wait_for(timeout=25000)
        print("[Playwright] Grant application draft loaded!")

        # Wait for SMART objectives and work packages to render
        obj_header = page.locator("text=Obiective SMART")
        await obj_header.wait_for(timeout=10000)
        await page.wait_for_selector("text=Pachete de Lucru (WP1–WP4)", timeout=10000)
        print("[Playwright] SMART Objectives & WP1-WP4 rendered successfully!")

        # Scroll to SMART objectives & Work Packages
        await obj_header.scroll_into_view_if_needed()
        await page.wait_for_timeout(1000)

        screenshot2 = os.path.join(ARTIFACT_DIR, "screenshot_mysmis_narrative_view.png")
        await page.screenshot(path=screenshot2)
        print(f"[Playwright] Saved screenshot 2: {screenshot2}")

        # Scroll to Deviz General & DNSH
        dnsh = page.locator("text=Matricea DNSH")
        if await dnsh.count() > 0:
            await dnsh.scroll_into_view_if_needed()
            await page.wait_for_timeout(1000)
            screenshot3 = os.path.join(ARTIFACT_DIR, "screenshot_mysmis_financial_dnsh.png")
            await page.screenshot(path=screenshot3)
            print(f"[Playwright] Saved screenshot 3: {screenshot3}")

        await browser.close()
        print("[Playwright] All browser verification steps completed successfully!")

if __name__ == "__main__":
    asyncio.run(main())
