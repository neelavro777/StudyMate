"""
Scrape route — accepts a URL, crawls it with Crawl4AI, returns fit markdown.
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, HttpUrl

from services.crawler import crawl_url

router = APIRouter(tags=["scrape"])


class ScrapeRequest(BaseModel):
    url: HttpUrl
    threshold: float = 0.45


class ScrapeResponse(BaseModel):
    url: str
    title: str
    fit_markdown: str
    method: str


@router.post("/scrape", response_model=ScrapeResponse)
async def scrape(req: ScrapeRequest):
    """
    Crawl a URL and return cleaned markdown.
    Uses PruningContentFilter; falls back to full page if result is too short.
    """
    url_str = str(req.url)
    try:
        result = await crawl_url(url_str, threshold=req.threshold)
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail=f"Crawl failed for {url_str}: {exc}"
        ) from exc

    if not result.fit_markdown.strip():
        raise HTTPException(
            status_code=422, detail=f"No content extracted from {url_str}"
        )

    return ScrapeResponse(
        url=result.url,
        title=result.title,
        fit_markdown=result.fit_markdown,
        method=result.method,
    )
