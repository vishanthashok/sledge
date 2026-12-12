from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Optional

from tavily import TavilyClient

from config import API_TIMEOUT_SECONDS, get_tavily_api_key


@dataclass
class PageDocument:
    url: str
    title: str
    content: str


def _get_client() -> TavilyClient:
    return TavilyClient(api_key=get_tavily_api_key())


def _search_sync(
    query: str,
    *,
    search_depth: str = "advanced",
    max_results: int = 8,
    include_domains: Optional[list[str]] = None,
) -> list[dict]:
    client = _get_client()
    kwargs: dict = {
        "query": query,
        "search_depth": search_depth,
        "max_results": max_results,
    }
    if include_domains:
        kwargs["include_domains"] = include_domains
    resp = client.search(**kwargs, timeout=API_TIMEOUT_SECONDS)
    return list(resp.get("results", []))


def _extract_sync(urls: list[str]) -> list[dict]:
    if not urls:
        return []
    client = _get_client()
    resp = client.extract(urls=urls, timeout=API_TIMEOUT_SECONDS)
    return list(resp.get("results", []))


async def tavily_search(
    query: str,
    *,
    search_depth: str = "advanced",
    max_results: int = 8,
    include_domains: Optional[list[str]] = None,
) -> list[dict]:
    return await asyncio.wait_for(
        asyncio.to_thread(
            _search_sync,
            query,
            search_depth=search_depth,
            max_results=max_results,
            include_domains=include_domains,
        ),
        timeout=API_TIMEOUT_SECONDS + 2.0,
    )


async def tavily_extract(urls: list[str]) -> list[dict]:
    if not urls:
        return []
    try:
        return await asyncio.wait_for(
            asyncio.to_thread(_extract_sync, urls),
            timeout=API_TIMEOUT_SECONDS + 2.0,
        )
    except Exception:
        # Extraction can fail on some real-estate sites; fall back to search snippets
        return []


def merge_search_and_extracts(
    search_results: list[dict],
    extracted_results: list[dict],
    max_chars_per_doc: int = 6000,
) -> list[PageDocument]:
    by_url: dict[str, PageDocument] = {}
    for item in search_results:
        url = (item.get("url") or "").strip()
        if not url:
            continue
        title = (item.get("title") or url).strip()
        snippet = (item.get("content") or "").strip()
        if url not in by_url:
            by_url[url] = PageDocument(url=url, title=title, content=snippet)
        elif snippet and snippet not in by_url[url].content:
            by_url[url].content = f"{by_url[url].content}\n{snippet}".strip()

    for item in extracted_results:
        url = (item.get("url") or "").strip()
        if not url:
            continue
        raw_content = (item.get("raw_content") or item.get("content") or "").strip()
        if not raw_content:
            continue
        clipped = raw_content[:max_chars_per_doc]
        if url in by_url:
            snippet = by_url[url].content
            combined = f"{snippet}\n\n--- EXTRACTED PAGE ---\n{clipped}" if snippet else clipped
            by_url[url].content = combined[: max_chars_per_doc + 1500]
        else:
            by_url[url] = PageDocument(url=url, title=url, content=clipped)

    return list(by_url.values())
