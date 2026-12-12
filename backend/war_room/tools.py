from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import json
import re
from typing import Any, Callable, Optional

from tavily import TavilyClient

from config import TOOL_TIMEOUT_SECONDS, get_tavily_api_key
from schemas import AgentEvent, AgentName, SourceItem

TAVILY_TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "name": "web_search",
        "description": (
            "Search the live web using Tavily (advanced search depth, 3 chunks per source). "
            "Use for comparable sales, FEMA flood maps, nearby highways/construction, permits, "
            "and Austin/ZIP housing market trends."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query string"},
                "include_domains": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional list of domains to restrict search to",
                },
                "time_range": {
                    "type": "string",
                    "enum": ["day", "week", "month", "year"],
                    "description": "Optional recency filter",
                },
                "max_results": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 8,
                    "description": "Maximum results to return (<=8, default 6)",
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "extract_page",
        "description": (
            "Extract full page text from up to 5 URLs using Tavily advanced extraction. "
            "Use to read full property details, sold comps, or official reports."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "urls": {
                    "type": "array",
                    "items": {"type": "string"},
                    "minItems": 1,
                    "maxItems": 5,
                    "description": "List of up to 5 URLs to extract",
                }
            },
            "required": ["urls"],
        },
    },
    {
        "name": "map_site",
        "description": (
            "Discover relevant page URLs on a website (e.g., traviscad.org, austintexas.gov, fema.gov) "
            "matching specific instructions."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "Base website URL to map"},
                "instructions": {
                    "type": "string",
                    "description": "Natural-language instructions for which pages to find",
                },
            },
            "required": ["url", "instructions"],
        },
    },
    {
        "name": "crawl_site",
        "description": (
            "Crawl up to 10 pages on a site matching instructions and return extracted text."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "Starting URL to crawl"},
                "instructions": {
                    "type": "string",
                    "description": "Instructions describing what content to collect",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 10,
                    "description": "Max pages to crawl (<=10, default 5)",
                },
            },
            "required": ["url", "instructions"],
        },
    },
]


def normalize_text(text: str) -> str:
    """Normalize text for reliable quote-in-extract substring verification."""
    t = text.lower()
    t = t.replace("\u2018", "'").replace("\u2019", "'")
    t = t.replace("\u201c", '"').replace("\u201d", '"')
    t = t.replace("\u2013", "-").replace("\u2014", "-")
    t = re.sub(r"\s+", " ", t).strip()
    return t


@dataclass
class ToolLogEntry:
    agent: str
    tool: str
    args: dict[str, Any]
    summary: str
    url: Optional[str] = None


@dataclass
class WarRoomContext:
    """Shared state across all War Room agents: extracted text corpus, tool log, stats, event queue."""

    event_queue: asyncio.Queue[Any]
    corpus: dict[str, str] = field(default_factory=dict)
    titles: dict[str, str] = field(default_factory=dict)
    tool_logs: list[ToolLogEntry] = field(default_factory=list)
    total_tool_calls: int = 0
    pages_read_urls: set[str] = field(default_factory=set)
    agents_run: set[str] = field(default_factory=set)

    # Both maps belong to this investigation. Nothing is shared across properties.
    tool_cache: dict[str, str] = field(default_factory=dict)
    pending: dict[str, asyncio.Event] = field(default_factory=dict)

    def emit(self, event: Any) -> None:
        if isinstance(event, AgentEvent):
            event = event.model_copy(update={"stats": {
                "tool_calls": self.total_tool_calls,
                "pages_read": len(self.pages_read_urls),
            }})
        self.event_queue.put_nowait(event)

    def record_source(self, url: str, text: str, title: Optional[str] = None, counted_page: bool = False) -> None:
        u = (url or "").strip()
        if not u:
            return
        if title and u not in self.titles:
            self.titles[u] = title.strip()
        elif u not in self.titles:
            self.titles[u] = u
        cleaned = (text or "").strip()
        if not cleaned:
            return
        if counted_page:
            self.pages_read_urls.add(u)
        if u not in self.corpus:
            self.corpus[u] = cleaned
        elif cleaned not in self.corpus[u]:
            self.corpus[u] = f"{self.corpus[u]}\n\n{cleaned}"

    def verify_quote(self, source_url: str, quote: str) -> bool:
        """Return True iff normalized quote appears in the stored text for source_url."""
        u = (source_url or "").strip()
        q = normalize_text(quote or "")
        if not u or not q or len(q) < 4:
            return False
        doc = self.corpus.get(u)
        if not doc:
            return False
        norm_doc = normalize_text(doc)
        if q in norm_doc:
            return True
        # Strip leading/trailing punctuation/quotes and retry once
        q_stripped = q.strip(" \"'.,;:!?()[]")
        return bool(q_stripped and len(q_stripped) >= 4 and q_stripped in norm_doc)

    def build_sources(self, cited_urls: list[str]) -> list[SourceItem]:
        seen: set[str] = set()
        items: list[SourceItem] = []
        for u in cited_urls:
            clean = (u or "").strip()
            if clean and clean not in seen:
                seen.add(clean)
                items.append(SourceItem(title=self.titles.get(clean, clean), url=clean))
        return items


def _get_tavily_client() -> TavilyClient:
    return TavilyClient(api_key=get_tavily_api_key())


def _exec_web_search_sync(args: dict[str, Any]) -> dict[str, Any]:
    client = _get_tavily_client()
    query = str(args.get("query", "")).strip()
    max_results = min(max(int(args.get("max_results", 6)), 1), 8)
    kwargs: dict[str, Any] = {
        "query": query,
        "search_depth": "advanced",
        "chunks_per_source": 3,
        "max_results": max_results,
        "timeout": TOOL_TIMEOUT_SECONDS,
    }
    if args.get("include_domains"):
        kwargs["include_domains"] = list(args["include_domains"])
    if args.get("time_range") in ("day", "week", "month", "year"):
        kwargs["time_range"] = args["time_range"]
    return client.search(**kwargs)


def _exec_extract_page_sync(args: dict[str, Any]) -> dict[str, Any]:
    client = _get_tavily_client()
    urls = [str(u).strip() for u in (args.get("urls") or []) if str(u).strip()][:5]
    if not urls:
        return {"results": []}
    return client.extract(urls=urls, extract_depth="advanced", timeout=TOOL_TIMEOUT_SECONDS)


def _exec_map_site_sync(args: dict[str, Any]) -> dict[str, Any]:
    client = _get_tavily_client()
    url = str(args.get("url", "")).strip()
    instructions = str(args.get("instructions", "")).strip()
    return client.map(
        url=url,
        instructions=instructions or None,
        limit=10,
        timeout=TOOL_TIMEOUT_SECONDS,
    )


def _exec_crawl_site_sync(args: dict[str, Any]) -> dict[str, Any]:
    client = _get_tavily_client()
    url = str(args.get("url", "")).strip()
    instructions = str(args.get("instructions", "")).strip()
    limit = min(max(int(args.get("limit", 5)), 1), 10)
    return client.crawl(
        url=url,
        instructions=instructions or None,
        limit=limit,
        extract_depth="advanced",
        timeout=TOOL_TIMEOUT_SECONDS,
    )


def _format_tool_detail(tool_name: str, args: dict[str, Any]) -> tuple[str, Optional[str]]:
    if tool_name == "web_search":
        q = str(args.get("query", "")).strip()
        domains = args.get("include_domains")
        suffix = f" ({', '.join(domains[:3])})" if domains else ""
        return f"web_search: {q}{suffix}", None
    if tool_name == "extract_page":
        urls = [str(u) for u in (args.get("urls") or [])][:5]
        first = urls[0] if urls else None
        return f"extract_page: {len(urls)} URL(s)", first
    if tool_name == "map_site":
        url = str(args.get("url", "")).strip()
        instr = str(args.get("instructions", "")).strip()
        return f"map_site: {url} — {instr[:80]}", url or None
    if tool_name == "crawl_site":
        url = str(args.get("url", "")).strip()
        instr = str(args.get("instructions", "")).strip()
        return f"crawl_site: {url} — {instr[:80]}", url or None
    return f"{tool_name}: {json.dumps(args)[:120]}", None


async def execute_tavily_tool(
    ctx: WarRoomContext,
    agent: AgentName,
    tool_name: str,
    args: dict[str, Any],
) -> str:
    """Coalesce identical parallel calls. Failed or empty responses can be retried."""
    key = json.dumps([tool_name, args], sort_keys=True)
    while key in ctx.pending:
        await ctx.pending[key].wait()
    if key in ctx.tool_cache:
        detail, url = _format_tool_detail(tool_name, args)
        ctx.emit(AgentEvent(agent=agent, action="thinking", detail=f"Reusing source: {detail}", url=url))
        return ctx.tool_cache[key]

    ctx.pending[key] = asyncio.Event()
    try:
        response = await _fetch_tool(ctx, agent, tool_name, args)
        if json.loads(response).get("results"):
            ctx.tool_cache[key] = response
        return response
    finally:
        ctx.pending.pop(key).set()


async def _fetch_tool(
    ctx: WarRoomContext, agent: AgentName, tool_name: str, args: dict[str, Any]
) -> str:
    detail, primary_url = _format_tool_detail(tool_name, args)
    ctx.total_tool_calls += 1
    ctx.emit(AgentEvent(agent=agent, action="tool_call", detail=detail, url=primary_url))

    fn_map: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
        "web_search": _exec_web_search_sync,
        "extract_page": _exec_extract_page_sync,
        "map_site": _exec_map_site_sync,
        "crawl_site": _exec_crawl_site_sync,
    }
    fn = fn_map.get(tool_name)
    if fn is None:
        err = f"Unknown tool: {tool_name}"
        ctx.tool_logs.append(ToolLogEntry(agent=agent, tool=tool_name, args=args, summary=err))
        return json.dumps({"error": err})

    try:
        raw = await asyncio.wait_for(asyncio.to_thread(fn, args), timeout=TOOL_TIMEOUT_SECONDS)
    except asyncio.TimeoutError:
        err = f"{tool_name} timed out after {TOOL_TIMEOUT_SECONDS:.0f}s"
        ctx.tool_logs.append(ToolLogEntry(agent=agent, tool=tool_name, args=args, summary=err, url=primary_url))
        return json.dumps({"error": err})
    except Exception:
        err = f"{tool_name} unavailable. Try another source."
        ctx.tool_logs.append(ToolLogEntry(agent=agent, tool=tool_name, args=args, summary=err, url=primary_url))
        return json.dumps({"error": err})

    compact_results: list[dict[str, Any]] = []
    if tool_name == "web_search":
        for item in raw.get("results", []):
            url = (item.get("url") or "").strip()
            title = (item.get("title") or url).strip()
            content = (item.get("content") or "").strip()
            if url:
                ctx.record_source(url, content, title=title, counted_page=True)
                compact_results.append(
                    {"url": url, "title": title, "content": content[:2200]}
                )
        summary = f"web_search returned {len(compact_results)} results"
    elif tool_name == "extract_page":
        for item in raw.get("results", []):
            url = (item.get("url") or "").strip()
            content = (item.get("raw_content") or item.get("content") or "").strip()
            if url:
                ctx.record_source(url, content, counted_page=True)
                compact_results.append({"url": url, "content": content[:3500]})
        summary = f"extract_page extracted {len(compact_results)} pages"
    elif tool_name == "map_site":
        urls = [str(u) for u in (raw.get("results") or [])][:15]
        compact_results = [{"url": u} for u in urls]
        summary = f"map_site found {len(urls)} URLs"
    elif tool_name == "crawl_site":
        for item in raw.get("results", []):
            url = (item.get("url") or "").strip()
            content = (item.get("raw_content") or item.get("content") or "").strip()
            if url:
                ctx.record_source(url, content, counted_page=True)
                compact_results.append({"url": url, "content": content[:2500]})
        summary = f"crawl_site crawled {len(compact_results)} pages"
    else:
        summary = "ok"

    ctx.tool_logs.append(
        ToolLogEntry(agent=agent, tool=tool_name, args=args, summary=summary, url=primary_url)
    )
    return json.dumps({"results": compact_results})
