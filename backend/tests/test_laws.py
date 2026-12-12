from __future__ import annotations

import asyncio
from pathlib import Path
import sys

import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from pipeline.laws import OFFICIAL_LAW_DOMAINS, fetch_texas_protest_laws


def test_fetch_texas_protest_laws_queries_official_domains_and_homestead(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict] = []

    async def fake_search(query: str, *, search_depth: str = "basic", max_results: int = 3, include_domains=None):
        calls.append({"query": query, "include_domains": include_domains})
        if "41.41" in query:
            return [
                {
                    "url": "https://statutes.capitol.texas.gov/Docs/TX/htm/TX.41.htm",
                    "title": "Texas Tax Code Chapter 41 — Local Review",
                    "content": "Sec. 41.41. RIGHT OF PROTEST. A property owner is entitled to protest the appraised value or unequal appraisal of property.",
                }
            ]
        if "41.43" in query:
            return [
                {
                    "url": "https://comptroller.texas.gov/taxes/property-tax/protests/index.php",
                    "title": "Property Tax Protests — Texas Comptroller",
                    "content": "Under Tax Code Section 41.43(b)(3), the appraised value may not exceed the median appraised value of comparable properties.",
                }
            ]
        if "23.23" in query:
            return [
                {
                    "url": "https://statutes.capitol.texas.gov/Docs/TX/htm/TX.23.htm",
                    "title": "Texas Tax Code Chapter 23 — Appraisal Methods",
                    "content": "Sec. 23.23. LIMITATION ON APPRAISED VALUE OF RESIDENCE HOMESTEAD (10 percent cap).",
                }
            ]
        return [
            {
                "url": "https://traviscad.org/protests",
                "title": "Filing a Protest — Travis Central Appraisal District",
                "content": "Protests must be filed by May 15 or 30 days after the notice of appraised value using Form 50-132.",
            }
        ]

    monkeypatch.setattr("pipeline.laws.tavily_search", fake_search)

    citations, docs = asyncio.run(fetch_texas_protest_laws(homestead_cap_flag=True))
    assert len(calls) == 4
    assert all(c["include_domains"] == OFFICIAL_LAW_DOMAINS for c in calls)
    urls = {c.url for c in citations}
    assert "https://statutes.capitol.texas.gov/Docs/TX/htm/TX.41.htm" in urls
    assert "https://statutes.capitol.texas.gov/Docs/TX/htm/TX.23.htm" in urls
    assert "https://traviscad.org/protests" in urls
    assert len(docs) == len(citations)
