"""
Embed route — proxy to OpenRouter embeddings (qwen/qwen3-embedding-8b).
"""
import asyncio
import os

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter(tags=["embed"])

OPENROUTER_URL = "https://openrouter.ai/api/v1/embeddings"
EMBED_MODEL = "qwen/qwen3-embedding-8b"
MAX_RETRIES = 5
BASE_DELAY_MS = 1.0  # seconds


class EmbedRequest(BaseModel):
    texts: list[str]


class EmbedResponse(BaseModel):
    embeddings: list[list[float]]


async def _fetch_embeddings(texts: list[str]) -> list[list[float]]:
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        raise RuntimeError("OPENROUTER_API_KEY environment variable is not set")

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    payload = {"model": EMBED_MODEL, "input": texts}

    async with httpx.AsyncClient(timeout=120) as client:
        for attempt in range(MAX_RETRIES + 1):
            resp = await client.post(OPENROUTER_URL, headers=headers, json=payload)
            if resp.status_code == 200:
                data = resp.json()
                return [item["embedding"] for item in data["data"]]

            is_retryable = resp.status_code == 429 or resp.status_code >= 500
            if is_retryable and attempt < MAX_RETRIES:
                retry_after = resp.headers.get("retry-after")
                delay = (
                    float(retry_after)
                    if retry_after and retry_after.isdigit()
                    else BASE_DELAY_MS * (2**attempt)
                )
                await asyncio.sleep(delay)
                continue

            raise RuntimeError(
                f"OpenRouter API error {resp.status_code}: {resp.text[:500]}"
            )

    raise RuntimeError("Exhausted retries for OpenRouter embeddings API")


@router.post("/embed", response_model=EmbedResponse)
async def embed(req: EmbedRequest):
    """Embed an array of text strings using qwen/qwen3-embedding-8b via OpenRouter."""
    if not req.texts:
        raise HTTPException(status_code=400, detail="'texts' array must be non-empty")

    MAX_TEXT_LENGTH = 8000
    truncated = [t[:MAX_TEXT_LENGTH] for t in req.texts]

    try:
        embeddings = await _fetch_embeddings(truncated)
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return EmbedResponse(embeddings=embeddings)
