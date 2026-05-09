"""
Crawl4AI wrapper for web scraping with content pruning.
"""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from crawl4ai import AsyncWebCrawler, CrawlerRunConfig
from crawl4ai.content_filter_strategy import PruningContentFilter
from crawl4ai.markdown_generation_strategy import DefaultMarkdownGenerator


@dataclass
class CrawlResult:
    url: str
    title: str
    fit_markdown: str
    raw_markdown: str
    method: str  # "pruning" or "full"


def _crawl_sync(url: str, threshold: float) -> CrawlResult:
    """
    Run the async crawl in a brand-new event loop inside a worker thread.

    On Windows the ProactorEventLoop that uvicorn/FastAPI uses does not play
    nicely with Playwright sub-processes when they are launched from an
    already-running loop. Creating an isolated loop in a thread avoids that
    conflict entirely.
    """
    async def _run() -> CrawlResult:
        pruning_filter = PruningContentFilter(threshold=threshold)
        md_generator = DefaultMarkdownGenerator(content_filter=pruning_filter)
        config = CrawlerRunConfig(markdown_generator=md_generator)

        async with AsyncWebCrawler(verbose=False) as crawler:
            result = await crawler.arun(url=url, config=config)

        fit_md = result.markdown.fit_markdown if result.markdown else ""
        raw_md = result.markdown.raw_markdown if result.markdown else ""

        if len(fit_md.strip()) < 200:
            fit_md = raw_md
            method = "full"
        else:
            method = "pruning"

        title = result.metadata.get("title", "") if result.metadata else ""

        return CrawlResult(
            url=url,
            title=title,
            fit_markdown=fit_md,
            raw_markdown=raw_md,
            method=method,
        )

    return asyncio.run(_run())


async def crawl_url(url: str, threshold: float = 0.45) -> CrawlResult:
    """
    Crawl a URL and return cleaned markdown content.
    Runs the actual crawl in a dedicated thread so it gets its own event loop,
    avoiding ProactorEventLoop/Playwright conflicts on Windows inside FastAPI.
    """
    loop = asyncio.get_running_loop()
    with ThreadPoolExecutor(max_workers=1) as pool:
        return await loop.run_in_executor(pool, _crawl_sync, url, threshold)
