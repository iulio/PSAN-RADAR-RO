"""Live, cached read-only scanner for MIPE's official active-call portal."""

from __future__ import annotations

import asyncio
import re
import threading
import unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from html.parser import HTMLParser
from typing import Optional
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit, urlunsplit
from urllib.request import Request, urlopen

from pydantic import BaseModel


SOURCE_URL = "https://oportunitati-ue.gov.ro/apeluri/?_sfm_status=activ"
CACHE_TTL_SECONDS = 15 * 60
REQUEST_TIMEOUT_SECONDS = 12
MAX_PAGES = 200
_VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}


class FundingOpportunity(BaseModel):
    title: str
    official_url: str
    programme: Optional[str] = None
    action_type: Optional[str] = None
    status: str = "Activ"
    opening_date: Optional[str] = None
    deadline: Optional[str] = None
    supported_programme_key: Optional[str] = None


class FundingOpportunitiesResponse(BaseModel):
    source_url: str
    checked_at: str
    fetched_at: Optional[str] = None
    cache_state: str
    stale: bool
    total: int
    page_count: int
    calls: list[FundingOpportunity]
    error: Optional[str] = None


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: Optional[datetime]) -> Optional[str]:
    return value.isoformat() if value else None


def resolve_supported_programme(programme: Optional[str]) -> Optional[str]:
    """Map only explicit portal programme labels to a supported dossier template."""
    value = " ".join(_fold(programme or "").split())
    if not value:
        return None
    if value == "poids" or "programul incluziune si demnitate sociala" in value:
        return "PoIDS"
    if value == "pnras" or "pnras" in value:
        return "PNRAS"
    if "fondul pentru modernizare" in value:
        return "Fondul pentru Modernizare"
    if "afir" in value and any(term in value for term in ("fitodepur", "dr-27", "ntpa")):
        return "AFIR Fitodepurare"
    if (
        value in {"programul regional", "programe regionale"}
        or value.startswith("program regional ")
        or "programul regional " in value
    ):
        return "Programul Regional"
    return None


def _fold(value: str) -> str:
    """Normalize Romanian legacy/modern diacritics for matching official labels."""
    return unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii").casefold()


def _clean_lines(value: str) -> list[str]:
    return [re.sub(r"\s+", " ", part).strip(" \t:|•–-") for part in value.splitlines() if part.strip(" \t:|•–-")]


def _metadata(lines: list[str], labels: tuple[str, ...]) -> Optional[str]:
    for line in lines:
        for label in labels:
            match = re.match(rf"^{label}\s*[:\-–|]\s*(.+)$", line, flags=re.IGNORECASE)
            if match:
                return match.group(1).strip()
    return None


def _date_after_label(lines: list[str], labels: tuple[str, ...]) -> Optional[str]:
    date_pattern = (
        r"\b(?:\d{1,2}[./-]\d{1,2}[./-]\d{4}|\d{4}-\d{2}-\d{2}|"
        r"\d{1,2}\s+(?:ianuarie|februarie|martie|aprilie|mai|iunie|iulie|"
        r"august|septembrie|octombrie|noiembrie|decembrie)\s+\d{4})\b"
    )
    for line in lines:
        if any(re.search(label, _fold(line), flags=re.IGNORECASE) for label in labels):
            match = re.search(date_pattern, line, flags=re.IGNORECASE)
            if match:
                return match.group(0)
    return None


def _card_field(
    card: dict,
    label_patterns: tuple[str, ...],
    lines: list[str],
    fallback_labels: tuple[str, ...],
) -> Optional[str]:
    for label, values in card["metadata"].items():
        if any(re.search(pattern, label) for pattern in label_patterns):
            clean_values = [value for value in values if value]
            if clean_values:
                return " · ".join(clean_values)
    return _metadata(lines, fallback_labels)


class _CallListParser(HTMLParser):
    """Collect listing cards and pagination links without depending on a DOM package."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.cards: list[dict] = []
        self.page_numbers: set[int] = set()
        self._card: Optional[dict] = None
        self._depth = 0
        self._anchor: Optional[dict] = None
        self._heading: Optional[dict] = None
        self._active_label: Optional[str] = None
        self._label_text: Optional[list[str]] = None
        self._value_text: Optional[list[str]] = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        attributes = dict(attrs)
        classes = set((attributes.get("class") or "").split())
        href = attributes.get("href")
        if href:
            page = parse_qs(urlsplit(href).query).get("sf_paged", [])
            if page and page[0].isdigit():
                self.page_numbers.add(int(page[0]))

        if self._card is None and tag == "div" and "item" in classes:
            self._card = {"text": [], "anchors": [], "headings": [], "metadata": {}}
            self._depth = 1
        elif self._card is not None:
            if tag not in _VOID_TAGS:
                self._depth += 1
            if tag in {"div", "p", "li", "br", "h2", "h3", "h4"}:
                self._card["text"].append("\n")
            if tag == "a" and href:
                self._anchor = {"href": href, "text": []}
                self._card["anchors"].append(self._anchor)
            if tag in {"h1", "h2", "h3", "h4"}:
                self._heading = {"tag": tag, "text": []}
            if tag == "p" and "label" in classes:
                self._label_text = []
                self._value_text = None
            elif tag == "p" and self._active_label:
                self._value_text = []

    def handle_endtag(self, tag: str) -> None:
        if self._card is None:
            return
        if tag in {"div", "p", "li", "h2", "h3", "h4"}:
            self._card["text"].append("\n")
        if tag == "a":
            self._anchor = None
        if tag == "p" and self._label_text is not None:
            self._active_label = _fold(" ".join(self._label_text)).strip()
            self._card["metadata"].setdefault(self._active_label, [])
            self._label_text = None
        elif tag == "p" and self._value_text is not None:
            value = re.sub(r"\s+", " ", " ".join(self._value_text)).strip()
            if value and self._active_label:
                self._card["metadata"].setdefault(self._active_label, []).append(value)
            self._value_text = None
        if tag in {"h1", "h2", "h3", "h4"} and self._heading:
            text = " ".join(self._heading["text"]).strip()
            if text:
                self._card["headings"].append(text)
            self._heading = None
        if tag not in _VOID_TAGS:
            self._depth -= 1
        if self._depth <= 0:
            self.cards.append(self._card)
            self._card = None
            self._depth = 0
            self._anchor = None
            self._heading = None
            self._active_label = None
            self._label_text = None
            self._value_text = None

    def handle_data(self, data: str) -> None:
        if self._card is None:
            return
        if data.strip():
            self._card["text"].append(data.strip())
            if self._anchor is not None:
                self._anchor["text"].append(data.strip())
            if self._heading is not None:
                self._heading["text"].append(data.strip())
            if self._label_text is not None:
                self._label_text.append(data.strip())
            if self._value_text is not None:
                self._value_text.append(data.strip())


def _safe_detail_url(href: str) -> Optional[str]:
    absolute = urljoin(SOURCE_URL, href)
    parsed = urlsplit(absolute)
    # Calls may link to a different official portal (e.g. EC Funding & Tenders).
    # Keep HTTPS-only and reject credential-bearing URLs; links originate in MIPE's list.
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        return None
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, parsed.query, ""))


def parse_active_calls(html: str) -> tuple[list[FundingOpportunity], int]:
    parser = _CallListParser()
    parser.feed(html)
    opportunities: list[FundingOpportunity] = []
    for card in parser.cards:
        anchors = [
            (anchor, _safe_detail_url(anchor["href"]))
            for anchor in card["anchors"]
            if _safe_detail_url(anchor["href"])
        ]
        if not anchors:
            continue
        lines = _clean_lines("".join(card["text"]))
        heading = next(iter(card["headings"]), "")
        title = heading or next((" ".join(anchor["text"]).strip() for anchor, _ in anchors if anchor["text"]), "")
        if not title:
            continue
        programme = _card_field(
            card,
            (r"program.*finant",),
            lines,
            (r"Program(?:ul|me)?", r"Program de finanțare"),
        )
        action_type = _card_field(
            card,
            (r"tip.*actiune", r"tip apel", r"actiune"),
            lines,
            (r"Tip(?:ul)?(?: de)? acțiune", r"Tip apel", r"Acțiune"),
        )
        status = _card_field(card, (r"status", r"stare"), lines, (r"Status", r"Stare")) or "Activ"
        opening_date = _card_field(card, (r"data deschider", r"data inceper", r"data start"), lines, ()) or _date_after_label(
            lines, (r"deschider", r"inceper", r"start")
        )
        deadline = _card_field(
            card,
            (
                r"^(?!.*\bmodel\b).*deadline",
                r"^(?!.*\bmodel\b).*termen.*limita",
                r"^(?!.*\bmodel\b).*data limita",
                r"^(?!.*\bmodel\b).*data inchider",
            ),
            lines,
            (),
        ) or _date_after_label(
            lines,
            (r"deadline", r"termen(?:ul)? limită", r"termen(?:ul)? limita", r"dat[ăa] limit[ăa]", r"închidere", r"inchidere"),
        )
        opportunities.append(FundingOpportunity(
            title=title,
            official_url=anchors[0][1],
            programme=programme,
            action_type=action_type,
            status=status,
            opening_date=opening_date,
            deadline=deadline,
            supported_programme_key=resolve_supported_programme(programme),
        ))
    return opportunities, max(parser.page_numbers, default=1)


def _fetch_html(url: str) -> str:
    request = Request(url, headers={"User-Agent": "PSAN-RADAR/1.0 (official active-call scanner)"})
    with urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
        charset = response.headers.get_content_charset() or "utf-8"
        return response.read().decode(charset, errors="replace")


def _page_url(page: int) -> str:
    parts = urlsplit(SOURCE_URL)
    query = parse_qs(parts.query)
    if page > 1:
        query["sf_paged"] = [str(page)]
    else:
        query.pop("sf_paged", None)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query, doseq=True), ""))


def _download_all_calls() -> tuple[list[FundingOpportunity], int]:
    first_html = _fetch_html(SOURCE_URL)
    first_page_calls, page_count = parse_active_calls(first_html)
    if not first_page_calls:
        raise RuntimeError("Portal response contained no parseable active-call cards.")
    if page_count > MAX_PAGES:
        raise RuntimeError(f"Portal pagination exceeded the safety limit ({MAX_PAGES} pages).")

    page_html: dict[int, str] = {1: first_html}
    if page_count > 1:
        with ThreadPoolExecutor(max_workers=8) as pool:
            futures = {pool.submit(_fetch_html, _page_url(page)): page for page in range(2, page_count + 1)}
            for future in as_completed(futures):
                page_html[futures[future]] = future.result()

    by_url: dict[str, FundingOpportunity] = {}
    for page in range(1, page_count + 1):
        calls, _ = parse_active_calls(page_html[page])
        for call in calls:
            by_url.setdefault(call.official_url, call)
    if not by_url:
        raise RuntimeError("No active-call cards were parsed across the portal pages.")
    return list(by_url.values()), page_count


_cache_lock = threading.Lock()
_cached_calls: Optional[list[FundingOpportunity]] = None
_cached_fetched_at: Optional[datetime] = None
_cached_page_count = 0


def _read_or_refresh(force_refresh: bool) -> FundingOpportunitiesResponse:
    global _cached_calls, _cached_fetched_at, _cached_page_count
    checked_at = _utc_now()
    with _cache_lock:
        if (
            not force_refresh
            and _cached_calls is not None
            and _cached_fetched_at is not None
            and (checked_at - _cached_fetched_at).total_seconds() < CACHE_TTL_SECONDS
        ):
            return FundingOpportunitiesResponse(
                source_url=SOURCE_URL,
                checked_at=_iso(_cached_fetched_at),
                fetched_at=_iso(_cached_fetched_at),
                cache_state="fresh",
                stale=False,
                total=len(_cached_calls),
                page_count=_cached_page_count,
                calls=_cached_calls,
            )

        try:
            calls, page_count = _download_all_calls()
        except Exception as exc:
            return FundingOpportunitiesResponse(
                source_url=SOURCE_URL,
                checked_at=_iso(checked_at),
                fetched_at=_iso(_cached_fetched_at),
                cache_state="stale" if _cached_calls is not None else "offline",
                stale=_cached_calls is not None,
                total=len(_cached_calls or []),
                page_count=_cached_page_count if _cached_calls is not None else 0,
                calls=_cached_calls or [],
                error=f"Official portal refresh failed ({exc.__class__.__name__}).",
            )

        _cached_calls = calls
        _cached_fetched_at = checked_at
        _cached_page_count = page_count
        return FundingOpportunitiesResponse(
            source_url=SOURCE_URL,
            checked_at=_iso(checked_at),
            fetched_at=_iso(checked_at),
            cache_state="fresh",
            stale=False,
            total=len(calls),
            page_count=page_count,
            calls=calls,
        )


async def get_active_opportunities(force_refresh: bool = False) -> FundingOpportunitiesResponse:
    """Return cached active calls or perform a bounded background-thread refresh."""
    return await asyncio.to_thread(_read_or_refresh, force_refresh)


def clear_cache_for_tests() -> None:
    """Reset module state for deterministic tests."""
    global _cached_calls, _cached_fetched_at, _cached_page_count
    with _cache_lock:
        _cached_calls = None
        _cached_fetched_at = None
        _cached_page_count = 0
