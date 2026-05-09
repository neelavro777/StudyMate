"""
Python Convex client wrapper for writing chunks, sections, and books.
Uses the official `convex` Python package.
"""
import os
from typing import Any

from convex import ConvexClient


def _client() -> ConvexClient:
    url = os.getenv("CONVEX_URL")
    if not url:
        raise RuntimeError("CONVEX_URL environment variable is not set")
    return ConvexClient(url)


def create_ingested_url(
    url: str,
    source: str,
    status: str = "scraping",
) -> str:
    """Create an ingestedUrls record and return the new document _id."""
    client = _client()
    import time

    return client.mutation(
        "ingestedUrls:create",
        {
            "url": url,
            "source": source,
            "status": status,
            "scrapedAt": int(time.time() * 1000),
        },
    )


def update_ingested_url_status(
    doc_id: str,
    status: str,
    error_message: str | None = None,
    chunk_ids: list[str] | None = None,
) -> None:
    """Update status (and optionally errorMessage / chunkIds) on an ingestedUrls doc."""
    client = _client()
    args: dict[str, Any] = {"id": doc_id, "status": status}
    if error_message is not None:
        args["errorMessage"] = error_message
    if chunk_ids is not None:
        args["chunkIds"] = chunk_ids
    client.mutation("ingestedUrls:updateStatus", args)


def find_ingested_url(url: str) -> dict | None:
    """Return the ingestedUrls doc for a URL, or None if not found."""
    client = _client()
    return client.query("ingestedUrls:findByUrl", {"url": url})
