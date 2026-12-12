from __future__ import annotations

import asyncio
from pydantic import BaseModel

from pipeline.search import PageDocument, tavily_search

OFFICIAL_LAW_DOMAINS = [
    "statutes.capitol.texas.gov",
    "comptroller.texas.gov",
    "traviscad.org",
]


class LawCitation(BaseModel):
    section: str
    title: str
    url: str
    excerpt: str


async def _search_law_topic(section: str, query: str) -> tuple[list[LawCitation], list[PageDocument]]:
    try:
        results = await tavily_search(
            query,
            search_depth="basic",
            max_results=3,
            include_domains=OFFICIAL_LAW_DOMAINS,
        )
    except Exception:
        return [], []

    citations: list[LawCitation] = []
    docs: list[PageDocument] = []
    for item in results:
        url = (item.get("url") or "").strip()
        if not url:
            continue
        title = (item.get("title") or section).strip()
        content = (item.get("content") or "").strip()
        if not content:
            continue
        citations.append(
            LawCitation(
                section=section,
                title=title,
                url=url,
                excerpt=content[:500],
            )
        )
        docs.append(PageDocument(url=url, title=title, content=content[:2000]))
        if len(citations) >= 2:
            break
    return citations, docs


async def fetch_texas_protest_laws(
    *,
    homestead_cap_flag: bool = False,
) -> tuple[list[LawCitation], list[PageDocument]]:
    """Pull live Texas Tax Code statutes and official TCAD/Comptroller protest rules via Tavily."""
    queries: list[tuple[str, str]] = [
        (
            "Texas Tax Code Sec. 41.41",
            "Texas Tax Code Section 41.41 right of protest appraised value unequal appraisal",
        ),
        (
            "Texas Tax Code Sec. 41.43(b)(3)",
            "Texas Tax Code Section 41.43 protest of determination of value or inequality of appraisal median appraised value",
        ),
        (
            "TCAD Filing & Form 50-132",
            "Travis Central Appraisal District protest deadline May 15 Form 50-132 Notice of Protest",
        ),
    ]
    if homestead_cap_flag:
        queries.append(
            (
                "Texas Tax Code Sec. 23.23",
                "Texas Tax Code Section 23.23 limitation on appraised value of residence homestead 10 percent",
            )
        )

    batches = await asyncio.gather(
        *(_search_law_topic(sec, q) for sec, q in queries),
        return_exceptions=True,
    )

    citations: list[LawCitation] = []
    docs: list[PageDocument] = []
    seen_urls: set[str] = set()

    for batch in batches:
        if isinstance(batch, Exception):
            continue
        batch_cites, batch_docs = batch
        for c in batch_cites:
            if c.url not in seen_urls:
                seen_urls.add(c.url)
                citations.append(c)
        for d in batch_docs:
            if all(existing.url != d.url for existing in docs):
                docs.append(d)

    return citations, docs
