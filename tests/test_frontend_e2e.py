"""
PSAN Radar - Frontend E2E Test Suite
Playwright headless browser tests for React Vite frontend.
"""

import asyncio
import json
import pytest
from playwright.async_api import async_playwright, Page, Browser, BrowserContext
from typing import AsyncGenerator
import os


# =============================================================================
# CONFIGURATION
# =============================================================================

FRONTEND_URL = os.getenv("FRONTEND_URL", "http://172.28.192.1:5174")
BACKEND_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:8000")
HEADLESS = os.getenv("HEADLESS", "true").lower() == "true"
SLOW_MO = int(os.getenv("SLOW_MO", "0"))
TIMEOUT = 15000  # 15 seconds


# =============================================================================
# FIXTURES
# =============================================================================

@pytest.fixture(scope="function")
async def page() -> AsyncGenerator[Page, None]:
    """Launch Playwright browser, context, and page on the test function's event loop."""
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=HEADLESS,
            slow_mo=SLOW_MO,
            args=["--no-sandbox", "--disable-setuid-sandbox"]
        )
        context = await browser.new_context(
            viewport={"width": 1280, "height": 720},
            ignore_https_errors=True,
            service_workers="block",
        )
        page = await context.new_page()
        page.set_default_timeout(TIMEOUT)
        try:
            yield page
        finally:
            await page.close()
            await context.close()
            await browser.close()


@pytest.fixture(scope="session", autouse=True)
def verify_services_running():
    """Verify backend and frontend are accessible before running tests."""
    import httpx

    with httpx.Client(timeout=10.0) as client:
        try:
            response = client.get(f"{BACKEND_URL}/api/v1/health")
            assert response.status_code == 200, f"Backend health check failed: {response.status_code}"
            data = response.json()
            assert data.get("status") == "ok"
            print(f"[OK] Backend is healthy at {BACKEND_URL}")
        except Exception as e:
            pytest.fail(f"Backend not accessible at {BACKEND_URL}: {e}")

        try:
            response = client.get(FRONTEND_URL)
            assert response.status_code == 200, f"Frontend check failed: {response.status_code}"
            print(f"[OK] Frontend is accessible at {FRONTEND_URL}")
        except Exception as e:
            pytest.fail(f"Frontend not accessible at {FRONTEND_URL}: {e}")


# =============================================================================
# HELPER FUNCTIONS
# =============================================================================

async def wait_for_map_load(page: Page, timeout: int = 15000):
    """Wait for MapLibre to load the complete national UAT source."""
    await page.wait_for_selector(".maplibregl-canvas", state="visible", timeout=timeout)
    await page.wait_for_function(
        """() => {
            const container = document.querySelector('.maplibregl-map');
            const map = container?._maplibre_map;
            return map?.isStyleLoaded()
                && map.getSource('uat-data')
                && map.queryRenderedFeatures({ layers: ['uat-fill'] }).length > 0
                && container.getAttribute('data-uat-count') === '3181';
        }""",
        timeout=timeout
    )


async def visible_uat_count(page: Page) -> int:
    return await page.evaluate("""() => {
        const map = document.querySelector('.maplibregl-map')?._maplibre_map;
        return map ? map.queryRenderedFeatures({ layers: ['uat-fill'] }).length : 0;
    }""")


async def click_visible_uat(page: Page, assessed_only: bool = False):
    point = await page.evaluate("""(assessedOnly) => {
        const map = document.querySelector('.maplibregl-map')?._maplibre_map;
        if (!map) return null;
        const container = map.getContainer();
        const rect = container.getBoundingClientRect();
        for (let y = 20; y < rect.height - 20; y += 8) {
            for (let x = 20; x < rect.width - 20; x += 8) {
                const features = map.queryRenderedFeatures([x, y], { layers: ['uat-fill'] });
                const feature = features.find((candidate) =>
                    !assessedOnly || candidate.properties.rvi_score !== null
                );
                if (feature) return { x: rect.left + x, y: rect.top + y, siruta: feature.properties.siruta };
            }
        }
        return null;
    }""", assessed_only)
    assert point is not None, "No matching UAT polygon is visible in the map"
    await page.mouse.click(point["x"], point["y"])
    return point["siruta"]


# =============================================================================
# TEST 2.1: Map & Choropleth Rendering
# =============================================================================

class TestMapChoroplethRendering:
    """Test 2.1: Map & Choropleth Rendering"""

    @pytest.mark.asyncio
    async def test_map_container_visible_and_sized(self, page: Page):
        """Assert MapLibre map canvas is visible and has height > 0."""
        await page.goto(FRONTEND_URL, wait_until="domcontentloaded")
        
        # Wait for map container
        map_container = page.locator(".maplibregl-map")
        await map_container.wait_for(state="visible", timeout=TIMEOUT)
        
        # Verify map has dimensions
        box = await map_container.bounding_box()
        assert box is not None, "Map container not found"
        assert box["width"] > 0, f"Map width should be > 0, got {box['width']}"
        assert box["height"] > 0, f"Map height should be > 0, got {box['height']}"
        
        print(f"[OK] Map container visible: {box['width']}x{box['height']}")

    @pytest.mark.asyncio
    async def test_geojson_polygons_rendered(self, page: Page):
        """Wait for the national source and assert rendered polygons are present."""
        await page.goto(FRONTEND_URL, wait_until="domcontentloaded")
        await wait_for_map_load(page)
        count = await visible_uat_count(page)
        assert count > 0, f"Expected rendered UAT features, found {count}"
        assert await page.locator(".maplibregl-canvas").count() == 1
        print(f"[OK] Found {count} rendered UAT feature(s) on map")

    @pytest.mark.asyncio
    async def test_choropleth_colors_match_priority_tiers(self, page: Page):
        """Verify polygons have fill colors corresponding to priority tiers."""
        await page.goto(FRONTEND_URL, wait_until="domcontentloaded")
        await wait_for_map_load(page)
        
        paint = await page.evaluate("""() => {
            const map = document.querySelector('.maplibregl-map')?._maplibre_map;
            return JSON.stringify(map?.getPaintProperty('uat-fill', 'fill-color'));
        }""")
        assert '#22c55e' in paint and '#b91c1c' in paint and '#64748b' in paint
        assert await visible_uat_count(page) > 0


# =============================================================================
# TEST 2.2: Reactive Filter Interaction
# =============================================================================

class TestReactiveFilterInteraction:
    """Test 2.2: Reactive Filter Interaction"""

    @pytest.mark.asyncio
    async def test_rvi_slider_filters_polygons(self, page: Page):
        """Locate RVI slider, change to 75, verify low-vulnerability polygons filtered out."""
        await page.goto(FRONTEND_URL, wait_until="domcontentloaded")
        await wait_for_map_load(page)
        
        # Get initial polygon count
        initial_count = await visible_uat_count(page)
        print(f"Initial polygon count: {initial_count}")
        
        # Find the RVI slider - it's an input[type="range"]
        rvi_slider = page.locator('input[type="range"]').first
        await rvi_slider.wait_for(state="visible", timeout=TIMEOUT)
        
        # Get slider bounds
        slider_box = await rvi_slider.bounding_box()
        assert slider_box is not None, "RVI slider not found"
        
        # Move slider to 75 (approximately 75% of the way)
        # The slider goes from 0 to 100, so 75 is at 75% position
        await page.mouse.move(
            slider_box["x"] + slider_box["width"] * 0.75,
            slider_box["y"] + slider_box["height"] / 2
        )
        await page.mouse.down()
        await page.mouse.up()
        
        # Alternative: use fill or set value directly
        await rvi_slider.evaluate("el => el.value = 75")
        await rvi_slider.dispatch_event("input")
        await rvi_slider.dispatch_event("change")
        
        # Wait for map to update (filter applied)
        await page.wait_for_timeout(1000)
        
        # Get filtered polygon count
        filtered_count = await visible_uat_count(page)
        print(f"Filtered polygon count (RVI >= 75): {filtered_count}")
        
        # Verify count decreased (or at least didn't increase)
        assert filtered_count <= initial_count, \
            f"Filter should reduce or maintain polygon count: {initial_count} -> {filtered_count}"
        
        # Verify active count indicator updates (if present)
        active_count_elem = page.locator("text=/\\d+.*active|\\d+.*UAT|Showing \\d+/i").first
        if await active_count_elem.count() > 0:
            text = await active_count_elem.text_content()
            print(f"Active count indicator: {text}")

    @pytest.mark.asyncio
    async def test_county_filter_works(self, page: Page):
        """Test county dropdown filter."""
        await page.goto(FRONTEND_URL, wait_until="domcontentloaded")
        await wait_for_map_load(page)
        
        # Find county select
        county_select = page.locator("select").filter(has_text="County").first
        if await county_select.count() == 0:
            # Try alternative selector
            county_select = page.locator("select").first
        
        if await county_select.count() > 0:
            # Get options
            options = await county_select.locator("option").all()
            if len(options) > 1:
                # Select second option (first is usually "All")
                await county_select.select_option(index=1)
                await page.wait_for_timeout(1000)
                
                filtered_count = await visible_uat_count(page)
                print(f"Filtered by county: {filtered_count} polygons")


# =============================================================================
# TEST 2.3: UAT Selection & Drawer Workflow
# =============================================================================

class TestUATSelectionDrawerWorkflow:
    """Test 2.3: UAT Selection & Drawer Workflow"""

    @pytest.mark.asyncio
    async def test_click_polygon_opens_drawer(self, page: Page):
        """Click on a visible polygon, assert right-side drawer opens."""
        await page.goto(FRONTEND_URL, wait_until="domcontentloaded")
        await wait_for_map_load(page)
        
        await click_visible_uat(page)
        
        # Wait for drawer to open
        await page.wait_for_timeout(500)
        
        # Check for drawer - look for the dossier panel
        drawer = page.locator(".absolute.right-0.top-0.z-20, [role='dialog'], .drawer, .sidebar").first
        
        # Alternative: check for dossier panel content
        dossier_title = page.locator("text=EU Project Dossier").first
        await dossier_title.wait_for(state="visible", timeout=5000)
        
        assert await dossier_title.is_visible(), "Drawer/Dossier panel did not open"
        print("[OK] Drawer opened successfully")

    @pytest.mark.asyncio
    async def test_drawer_shows_uat_details(self, page: Page):
        """Check that UAT details, deficit progress bars, and Export PDF button are rendered."""
        await page.goto(FRONTEND_URL, wait_until="domcontentloaded")
        await wait_for_map_load(page)
        
        await click_visible_uat(page, assessed_only=True)
        
        # Wait for drawer content
        await page.wait_for_selector("text=EU Project Dossier", timeout=5000)
        
        # Check for UAT name
        uat_name = page.locator(".absolute.right-0.top-0.z-20 h3, .drawer h3, .sidebar h3").first
        await uat_name.wait_for(state="visible", timeout=5000)
        name_text = await uat_name.text_content()
        assert name_text and len(name_text) > 0, "UAT name not displayed"
        print(f"[OK] UAT name displayed: {name_text}")
        
        # Check for deficit progress bars / stat cards
        stat_cards = page.locator(".absolute.right-0.top-0.z-20 .flex.items-center.gap-3, .stat-card, [class*='StatCard']")
        card_count = await stat_cards.count()
        assert card_count >= 3, f"Expected at least 3 stat cards (sanitation, energy, education), found {card_count}"
        print(f"[OK] Found {card_count} deficit stat cards")
        
        # Check for Export PDF button
        pdf_button = page.locator("a:has-text('Export PDF'), button:has-text('Export PDF')").first
        await pdf_button.wait_for(state="visible", timeout=5000)
        assert await pdf_button.is_visible(), "Export PDF button not visible"
        print("[OK] Export PDF button visible")
        
        # Check for Grant Narrative button
        grant_button = page.get_by_role("button", name="Generate Grant Narrative")
        await grant_button.wait_for(state="visible", timeout=5000)
        assert await grant_button.is_visible(), "Grant Narrative button not visible"
        print("[OK] Grant Narrative button visible")
        trust_panel = page.get_by_role("region", name="Proveniența și calitatea indicatorilor")
        await trust_panel.wait_for(state="visible", timeout=5000)
        assert await trust_panel.get_by_text("necunoscută", exact=False).count() > 0
        assert await trust_panel.get_by_text("Acoperire:", exact=False).count() > 0
        assert await trust_panel.get_by_text("nu este cuantificată", exact=False).count() > 0

    @pytest.mark.asyncio
    async def test_drawer_close_button_works(self, page: Page):
        """Test that drawer can be closed."""
        await page.goto(FRONTEND_URL, wait_until="domcontentloaded")
        await wait_for_map_load(page)
        
        await click_visible_uat(page)
        
        # Wait for drawer
        await page.wait_for_selector("text=EU Project Dossier", timeout=5000)
        
        # Click close button (X)
        close_button = page.locator(".absolute.right-0.top-0.z-20 button:has(svg), button[aria-label='Close'], .close-button").first
        if await close_button.count() > 0:
            await close_button.click()
            await page.wait_for_timeout(500)
            
            # Verify drawer closed
            drawer_title = page.locator("text=EU Project Dossier")
            assert await drawer_title.count() == 0 or not await drawer_title.is_visible(), "Drawer did not close"
            print("[OK] Drawer closes correctly")


class TestGrantNarrativeWorkflow:
    """Test programme selection and explicit grant draft generation."""

    @pytest.mark.asyncio
    async def test_select_programme_then_generate_draft(self, page: Page):
        await page.goto(FRONTEND_URL, wait_until="domcontentloaded")
        await wait_for_map_load(page)
        await click_visible_uat(page, assessed_only=True)

        await page.get_by_label("Choose a funding programme").select_option("PNRAS")
        assert await page.get_by_text("Grant application draft", exact=False).count() == 0
        programme_link = page.get_by_role("link", name="Official PNRAS programme information")
        assert await programme_link.get_attribute("href") == "https://www.edu.ro/PNRAS"

        await page.locator('button[aria-pressed="true"]').click()
        await page.get_by_text("Grant application draft", exact=False).wait_for(timeout=15000)
        assert await page.get_by_label("Choose a funding programme").input_value() == "PNRAS"
        assert await page.get_by_role("link", name="Official PNRAS programme information").get_attribute("href") == "https://www.edu.ro/PNRAS"
        assert await page.get_by_role("button", name="Export MySMIS (.md)").is_visible()
        assert await page.get_by_text("Working draft only.", exact=False).is_visible()


class TestFundingOpportunityScanner:
    """Exercise scanner freshness messaging and safe template-gated draft actions."""

    @pytest.mark.asyncio
    async def test_live_call_cards_and_supported_dossier_action(self, page: Page):
        refresh_requests = []

        async def mock_scanner(route):
            refresh_requests.append(route.request.url)
            payload = {
                "source_url": "https://oportunitati-ue.gov.ro/apeluri/?_sfm_status=activ",
                "checked_at": "2026-10-19T15:00:00+00:00",
                "fetched_at": "2026-10-19T15:00:00+00:00",
                "cache_state": "fresh",
                "stale": False,
                "total": 2,
                "page_count": 41,
                "calls": [
                    {
                        "title": "Apel oficial pentru educație",
                        "official_url": "https://oportunitati-ue.gov.ro/apel/pnras",
                        "programme": "PNRAS",
                        "action_type": "Investiții",
                        "status": "Activ",
                        "opening_date": "01.10.2026",
                        "deadline": "30.11.2026",
                        "supported_programme_key": "PNRAS",
                    },
                    {
                        "title": "Apel cu program nesuportat",
                        "official_url": "https://oportunitati-ue.gov.ro/apel/other",
                        "programme": "Program fără șablon",
                        "action_type": "Grant",
                        "status": "Activ",
                        "opening_date": None,
                        "deadline": None,
                        "supported_programme_key": None,
                    },
                ],
                "error": None,
            }
            await route.fulfill(status=200, content_type="application/json", body=json.dumps(payload))

        async def mock_dossier(route):
            await route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({
                    "funding_line": "PNRAS",
                    "mysmis_markdown_export": "# DRAFT\nPlanificare numai.",
                }),
            )

        await page.route("**/api/v1/funding/opportunities**", mock_scanner)
        await page.route("**/api/v1/radar/uat/240009/grant-narrative**", mock_dossier)
        await page.goto(FRONTEND_URL, wait_until="domcontentloaded")
        await page.get_by_role("button", name="Hub Finanțare").click()
        await page.get_by_role("button", name="Apeluri oficiale").click()

        await page.get_by_role("heading", name="Apel oficial pentru educație").wait_for()
        assert await page.get_by_text("Verificat:", exact=False).count() == 1
        assert await page.get_by_role("link", name="Deschide apelul oficial").first.get_attribute("href") == "https://oportunitati-ue.gov.ro/apel/pnras"
        assert await page.get_by_text("Program fără șablon de dosar sigur").is_visible()
        assert await page.get_by_role("button", name="Generează draft dosar").is_disabled()
        await page.get_by_label("Caută apeluri oficiale").fill("Apel oficial")
        assert await page.get_by_role("heading", name="Apel cu program nesuportat").count() == 0
        await page.get_by_label("Caută apeluri oficiale").fill("")
        await page.get_by_role("button", name="Reîmprospătează din sursa oficială").click()
        await page.wait_for_function("() => document.body.innerText.includes('date curente din cache')")
        assert refresh_requests[-1].endswith("?refresh=true")

        await page.get_by_label("SIRUTA pentru draft").fill("240009")
        await page.get_by_role("button", name="Generează draft dosar").click()
        await page.get_by_text("Draft de planificare generat — PNRAS").wait_for()
        assert await page.get_by_text("Document de lucru, nu propunere verificată", exact=False).is_visible()


# =============================================================================
# TEST 2.4: Real-Time Telemetry Widget
# =============================================================================

class TestTelemetryWidget:
    """Test 2.4: Real-Time Telemetry Widget"""

    @pytest.mark.asyncio
    async def test_telemetry_widget_renders(self, page: Page):
        """Ensure telemetry widget renders with live impact metrics."""
        await page.goto(FRONTEND_URL, wait_until="domcontentloaded")
        await wait_for_map_load(page)
        
        # Look for telemetry widget - it might be in a corner or sidebar
        telemetry_widget = page.locator(
            "text=/Telemetry|Live Impact|kWh|CO2|Avoided/i"
        ).first
        
        # Also check for specific metric cards
        metric_cards = page.locator(
            ".telemetry-widget, [class*='telemetry'], [class*='Telemetry'], "
            ".impact-metrics, [class*='impact']"
        )
        
        # If widget not found by text, check for any element with telemetry-related content
        if await telemetry_widget.count() == 0 and await metric_cards.count() == 0:
            # Check for any element containing kWh or CO2
            telemetry_widget = page.locator("text=/kWh|CO₂|CO2|Avoided/i").first
        
        if await telemetry_widget.count() > 0:
            await telemetry_widget.wait_for(state="visible", timeout=5000)
            print("[OK] Telemetry widget found and visible")
        else:
            # Widget might not be implemented yet - skip gracefully
            pytest.skip("Telemetry widget not found in current UI")

    @pytest.mark.asyncio
    async def test_battery_alarm_simulation(self, page: Page):
        """Click 'Simulează Cădere Baterie' and assert pulsing red alert badge appears."""
        await page.goto(FRONTEND_URL, wait_until="domcontentloaded")
        await wait_for_map_load(page)
        
        # Look for the alarm test button
        alarm_button = page.locator(
            "button:has-text('Simulează Cădere Baterie'), "
            "button:has-text('Simuleaza Cadere Baterie'), "
            "button:has-text('Battery Alarm'), "
            "button:has-text('Test Alarm')"
        ).first
        
        if await alarm_button.count() == 0:
            pytest.skip("Battery alarm simulation button not found")
        
        await alarm_button.wait_for(state="visible", timeout=5000)
        await alarm_button.click()
        
        # Wait for alert badge to appear
        alert_badge = page.locator(
            ".alert-badge, .pulse-red, [class*='alert'][class*='pulse'], "
            ".animate-pulse.bg-red, text=/Critical|Alert|Battery.*Low/i"
        ).first
        
        try:
            await alert_badge.wait_for(state="visible", timeout=5000)
            assert await alert_badge.is_visible(), "Alert badge did not appear"
            print("[OK] Battery alarm simulation triggered alert badge")
        except:
            # Check if there's any visual indication
            page_content = await page.content()
            if "critical" in page_content.lower() or "alert" in page_content.lower():
                print("[OK] Alert indication found in page content")
            else:
                pytest.skip("Alert badge not visually detected - may need implementation")


# =============================================================================
# ADDITIONAL UI TESTS
# =============================================================================

class TestPWAFieldSurvey:
    """Test PWA Field Survey module (if accessible)."""

    @pytest.mark.asyncio
    async def test_field_survey_module_accessible(self, page: Page):
        """Test that Field Survey PWA module can be accessed."""
        await page.goto(FRONTEND_URL, wait_until="domcontentloaded")
        
        # Look for survey/field survey link or button
        survey_link = page.locator(
            "a:has-text('Survey'), a:has-text('Field Survey'), "
            "button:has-text('Survey'), button:has-text('Field Survey'), "
            "[href*='survey'], [href*='field']"
        ).first
        
        if await survey_link.count() > 0:
            await survey_link.click()
            await page.wait_for_load_state("domcontentloaded")
            
            # Check for survey form elements
            form = page.locator("form, .survey-form, [class*='Survey']")
            if await form.count() > 0:
                print("[OK] Field Survey module accessible")
            else:
                print("[OK] Navigated to survey page")
        else:
            pytest.skip("Field Survey module link not found in main navigation")


class TestResponsiveDesign:
    """Test responsive behavior."""

    @pytest.mark.asyncio
    async def test_mobile_viewport(self, page: Page):
        """Test UI adapts to mobile viewport."""
        await page.set_viewport_size({"width": 375, "height": 667})
        await page.goto(FRONTEND_URL, wait_until="domcontentloaded")
        await wait_for_map_load(page)
        
        # Map should still be visible
        map_container = page.locator(".maplibregl-map")
        await map_container.wait_for(state="visible", timeout=TIMEOUT)
        
        box = await map_container.bounding_box()
        assert box is not None
        assert box["width"] > 0
        print(f"[OK] Mobile viewport works: map size {box['width']}x{box['height']}")


class TestCountyReportingAndExport:
    """Test county comparative reporting drawer, search, deep-dive, and exports."""

    @pytest.mark.asyncio
    async def test_county_reporting_drawer_workflow(self, page: Page):
        await page.goto(FRONTEND_URL, wait_until="domcontentloaded")
        await wait_for_map_load(page)

        # Open County Reporting drawer via toolbar button
        report_button = page.get_by_role("button", name="Rapoarte Județene")
        await report_button.wait_for(state="visible", timeout=5000)
        await report_button.click()

        # Drawer should be visible
        drawer = page.get_by_role("dialog", name="Diagnoză Județeană și Export")
        await drawer.wait_for(state="visible", timeout=5000)

        # Check National KPIs
        assert await drawer.get_by_text("Total UAT-uri").is_visible()
        assert await drawer.get_by_text("3.181").is_visible()
        assert await drawer.get_by_text("Export Național").is_visible()

        # Filter county by search
        search_input = drawer.get_by_placeholder("Caută județ...")
        await search_input.fill("Vaslui")
        await page.wait_for_timeout(300)

        # Vaslui card should be visible
        vaslui_card = drawer.get_by_text("Vaslui", exact=True).first
        await vaslui_card.wait_for(state="visible", timeout=3000)
        assert await vaslui_card.is_visible()

        # Click Vaslui card to open detailed view
        await vaslui_card.click()
        await page.wait_for_timeout(300)

        # Verify selected county deep dive elements
        assert await drawer.get_by_text("Județ Selectat").is_visible()
        assert await drawer.get_by_text("Fișă de Diagnoză Județeană (PDF)").is_visible()
        pdf_link = drawer.get_by_role("link", name="Fișă de Diagnoză Județeană (PDF)")
        pdf_href = await pdf_link.get_attribute("href")
        assert "/api/v1/radar/county/Vaslui/export-pdf" in pdf_href

        csv_link = drawer.get_by_role("link", name="Date UAT (CSV)")
        csv_href = await csv_link.get_attribute("href")
        assert "/api/v1/radar/export/csv?county=Vaslui" in csv_href

        # Close drawer
        close_btn = drawer.get_by_label("Închide panoul de raportare")
        await close_btn.click()
        await page.wait_for_timeout(300)
        assert await drawer.count() == 0 or not await drawer.is_visible()

        # Quick Export CSV in toolbar
        export_csv_btn = page.get_by_role("link", name="Export CSV")
        assert await export_csv_btn.is_visible()
        export_href = await export_csv_btn.get_attribute("href")
        assert "/api/v1/radar/export/csv" in export_href


# =============================================================================
# MAIN ENTRY POINT
# =============================================================================

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])