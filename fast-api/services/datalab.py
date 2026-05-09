"""
Async Datalab Marker API client.
Ported from datalab/scan_book.py to use httpx and asyncio.
"""
import asyncio
import os
from pathlib import Path

import httpx

MARKER_URL = "https://www.datalab.to/api/v1/marker"


def _api_key() -> str:
    key = os.getenv("DATALAB_API_KEY")
    if not key:
        raise RuntimeError("DATALAB_API_KEY environment variable is not set")
    return key


async def submit_pdf(pdf_bytes: bytes, filename: str) -> str:
    """Submit a PDF to Datalab Marker and return the request_check_url."""
    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(
            MARKER_URL,
            headers={"X-Api-Key": _api_key()},
            files={"file": (filename, pdf_bytes, "application/pdf")},
            data={
                "output_format": "json",
                "extract_images": "true",
                "use_llm": "false",
            },
        )
    resp.raise_for_status()
    data = resp.json()
    check_url = data.get("request_check_url")
    if not check_url:
        raise ValueError(f"No request_check_url in Datalab response: {data}")
    return check_url


async def poll_until_done(
    check_url: str,
    interval: int = 10,
    max_wait: int = 600,
) -> dict:
    """Poll Datalab until the job is complete. Returns the full result dict."""
    elapsed = 0
    async with httpx.AsyncClient(timeout=30) as client:
        while elapsed < max_wait:
            resp = await client.get(
                check_url, headers={"X-Api-Key": _api_key()}
            )
            resp.raise_for_status()
            data = resp.json()
            status = data.get("status")
            if status == "complete":
                return data
            if status == "error":
                raise RuntimeError(f"Datalab API returned error: {data}")
            await asyncio.sleep(interval)
            elapsed += interval
    raise TimeoutError(f"Datalab job did not complete within {max_wait}s")
