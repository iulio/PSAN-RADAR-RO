"""Focused offline tests for the official funding-call scanner and dossier mapping."""

import asyncio
import sys
from pathlib import Path

import httpx

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import funding_opportunities as scanner
import grant_narrative_agent as grants


def _portal_page(title: str, programme: str, page: int = 1, last_page: int = 1) -> str:
    return f"""
    <html><body>
      <div class="item">
        <h3><a href="/apel/{page}-{title.lower().replace(' ', '-')}">{title}</a></h3>
        <p>Program: {programme}</p>
        <p>Tip acțiune: Investiții locale</p>
        <p>Data deschiderii: 01.02.2026</p>
        <p>Termen limită: 30.11.2026</p>
        <p>Status: Activ</p>
      </div>
      <a href="/apeluri/?_sfm_status=activ&amp;sf_paged={last_page}">Ultima pagină</a>
    </body></html>
    """


def test_parse_call_metadata_pagination_and_safe_programme_mapping():
    calls, page_count = scanner.parse_active_calls(
        _portal_page("Apel pentru comunități", "PNRAS", page=1, last_page=4)
    )

    assert page_count == 4
    assert len(calls) == 1
    assert calls[0].title == "Apel pentru comunități"
    assert calls[0].programme == "PNRAS"
    assert calls[0].action_type == "Investiții locale"
    assert calls[0].opening_date == "01.02.2026"
    assert calls[0].deadline == "30.11.2026"
    assert calls[0].status == "Activ"
    assert calls[0].supported_programme_key == "PNRAS"
    assert calls[0].official_url == "https://oportunitati-ue.gov.ro/apel/1-apel-pentru-comunități"
    assert scanner.resolve_supported_programme("Digitalizarea IMM") is None


def test_parse_real_portal_metadata_layout_and_external_official_call_link():
    html = """
      <div class="item"><div class="text">
        <h4><a href="https://ec.europa.eu/funding/call/123">Apel regional</a></h4>
        <div class="row item-meta">
          <div><p class="label"><strong>Program de finanţare</strong></p>
            <p>Programe Regionale</p><p>Programul Regional Sud-Vest Oltenia</p>
          </div>
          <div><p class="label"><strong>Status</strong></p><p>Activ</p></div>
          <div><p class="label"><strong>Data deschiderii</strong></p><p>19 octombrie 2026</p></div>
          <div><p class="label"><strong>Model de termen limită</strong></p><p>single-stage</p></div>
          <div><p class="label"><strong>Data limită</strong></p><p>14 decembrie 2026 19:00</p></div>
          <div><p class="label"><strong>Tip Apel</strong></p><p>Competitiv</p></div>
        </div>
      </div></div>
    """
    calls, _ = scanner.parse_active_calls(html)
    assert len(calls) == 1
    assert calls[0].official_url == "https://ec.europa.eu/funding/call/123"
    assert calls[0].programme == "Programe Regionale · Programul Regional Sud-Vest Oltenia"
    assert calls[0].supported_programme_key == "Programul Regional"
    assert calls[0].status == "Activ"
    assert calls[0].opening_date == "19 octombrie 2026"
    assert calls[0].deadline == "14 decembrie 2026 19:00"
    assert calls[0].action_type == "Competitiv"


def test_download_fetches_every_advertised_page_and_deduplicates(monkeypatch):
    responses = {
        scanner.SOURCE_URL: _portal_page("Apel A", "PNRAS", page=1, last_page=3),
        scanner._page_url(2): _portal_page("Apel B", "Programul Regional", page=2, last_page=3),
        scanner._page_url(3): _portal_page("Apel C", "Programul Incluziune și Demnitate Socială", page=3, last_page=3),
    }
    requested = []

    def fake_fetch(url):
        requested.append(url)
        return responses[url]

    monkeypatch.setattr(scanner, "_fetch_html", fake_fetch)
    calls, page_count = scanner._download_all_calls()

    assert page_count == 3
    assert len(calls) == 3
    assert set(requested) == set(responses)
    assert {call.supported_programme_key for call in calls} == {
        "PNRAS", "Programul Regional", "PoIDS"
    }


def test_refresh_uses_ttl_cache_and_returns_labeled_stale_data_on_failure(monkeypatch):
    scanner.clear_cache_for_tests()
    calls = [scanner.FundingOpportunity(title="A", official_url="https://oportunitati-ue.gov.ro/a")]
    refresh_count = 0

    def successful_refresh():
        nonlocal refresh_count
        refresh_count += 1
        return calls, 2

    monkeypatch.setattr(scanner, "_download_all_calls", successful_refresh)
    first = asyncio.run(scanner.get_active_opportunities(force_refresh=True))
    cached = asyncio.run(scanner.get_active_opportunities())
    assert first.cache_state == "fresh" and first.page_count == 2
    assert cached.cache_state == "fresh"
    assert refresh_count == 1

    def failed_refresh():
        raise TimeoutError("upstream unavailable")

    monkeypatch.setattr(scanner, "_download_all_calls", failed_refresh)
    stale = asyncio.run(scanner.get_active_opportunities(force_refresh=True))
    assert stale.cache_state == "stale"
    assert stale.stale is True
    assert stale.fetched_at == first.fetched_at
    assert stale.checked_at != stale.fetched_at
    assert stale.error and stale.calls[0].title == "A"
    scanner.clear_cache_for_tests()


def test_offline_failure_without_last_good_data_is_not_reported_as_current(monkeypatch):
    scanner.clear_cache_for_tests()

    def failed_refresh():
        raise TimeoutError("upstream unavailable")

    monkeypatch.setattr(scanner, "_download_all_calls", failed_refresh)
    response = asyncio.run(scanner.get_active_opportunities(force_refresh=True))
    assert response.cache_state == "offline"
    assert response.stale is False
    assert response.fetched_at is None
    assert response.calls == []
    assert response.error
    scanner.clear_cache_for_tests()


def test_all_supported_canonical_programmes_generate_complete_planning_drafts(monkeypatch):
    dossier = {
        "uat_profile": {
            "siruta": 240009,
            "uat_name": "Comuna Test",
            "county": "Tulcea",
            "population": 1000,
            "households_total": 300,
            "rvi_score": 85.0,
            "priority_tier": "CRITICAL",
        },
        "identified_deficits": {
            "sanitation_percent": 35.0,
            "offgrid_percent": 45.0,
            "education_risk_percent": 25.0,
        },
        "recommended_interventions": [],
        "i_marginalization": 0.55,
    }

    async def unavailable_llm(_prompt):
        raise RuntimeError("not used in this offline test")

    monkeypatch.setattr(grants, "_call_llm", unavailable_llm)
    for programme in grants.FUNDING_PROGRAMMES_CATALOG:
        narrative = asyncio.run(grants.draft_grant_narrative(dossier, programme))
        assert narrative.funding_line == programme
        assert narrative.generated_by == "fallback-template"
        assert narrative.financial_plan.eu_grant_amount_eur > 0
        assert narrative.mysmis_markdown_export
        assert "DRAFT" in narrative.mysmis_markdown_export.upper()


def test_unknown_programme_is_rejected_by_endpoint_before_dossier_generation(monkeypatch):
    from main import app

    async def unexpected_draft(*args, **kwargs):
        raise AssertionError("Unknown programmes must not reach dossier generation.")

    import main
    monkeypatch.setattr(main, "draft_grant_narrative", unexpected_draft)

    async def request_unknown():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.post(
                "/api/v1/radar/uat/240009/grant-narrative",
                params={"funding_line": "invented programme"},
            )

    response = asyncio.run(request_unknown())
    assert response.status_code == 422
    assert "Unrecognized funding programme" in response.json()["detail"]


def test_grant_ideas_generation_endpoint():
    from main import app, _siruta_index
    from fastapi.testclient import TestClient

    client = TestClient(app)
    # Find a regular UAT and a geothermal UAT
    regular_siruta = next(
        s for s, entry in _siruta_index.items()
        if not entry["props"].get("has_geothermal") and entry["props"].get("rvi_score") is not None
        and entry["props"].get("assessment_status") != "UNAVAILABLE"
    )
    geo_siruta = next(s for s, entry in _siruta_index.items() if entry["props"].get("has_geothermal"))

    # 1. Regular UAT
    resp_reg = client.get(f"/api/v1/radar/uat/{regular_siruta}/grant-ideas")
    assert resp_reg.status_code == 200
    ideas_reg = resp_reg.json()
    assert len(ideas_reg) >= 4
    assert any(i["idea_id"] == "idea-offgrid-pv" for i in ideas_reg)
    assert any(i["idea_id"] == "idea-wetlands" for i in ideas_reg)
    assert any(i["idea_id"] == "idea-edupod" for i in ideas_reg)
    assert any(i["idea_id"] == "idea-integrated" for i in ideas_reg)

    # Geothermal overlays do not substitute for missing UAT indicator measurements.
    resp_geo = client.get(f"/api/v1/radar/uat/{geo_siruta}/grant-ideas")
    assert resp_geo.status_code == 409
    assert resp_geo.json()["detail"]["code"] == "assessment_unavailable"


def test_grant_narrative_with_idea_selection(monkeypatch):
    from main import app, _siruta_index
    from fastapi.testclient import TestClient

    async def mock_offline_llm(_prompt):
        raise RuntimeError("LLM offline")

    import grant_narrative_agent
    monkeypatch.setattr(grant_narrative_agent, "_call_llm", mock_offline_llm)

    client = TestClient(app)
    siruta = next(
        s for s, entry in _siruta_index.items()
        if entry["props"].get("assessment_status") != "UNAVAILABLE"
    )

    resp = client.post(
        f"/api/v1/radar/uat/{siruta}/grant-narrative",
        params={
            "funding_line": "Fondul pentru Modernizare",
            "idea_id": "idea-offgrid-pv",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["project_title"] != ""
    assert data["financial_plan"]["intervention_type"] == "OFFGRID_PV"
    assert data["financial_plan"]["eu_grant_amount_eur"] > 0
    assert len(data["pachete_de_lucru"]) == 4
    assert len(data["indicatori_monitorizare"]) >= 3
    assert len(data["matrice_riscuri"]) >= 2
    assert len(data["dnsh_matrix"]) == 6
    assert any(item["objective_code"] == "DNSH-1" for item in data["dnsh_matrix"])
    assert "# CERERE DE FINANȚARE MYSMIS 2021+" in data["mysmis_markdown_export"]

