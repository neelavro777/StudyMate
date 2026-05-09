"""
PDF routes — submit a PDF to Datalab Marker and poll for results.
"""
import asyncio

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import JSONResponse

from services.datalab import poll_until_done, submit_pdf

router = APIRouter(tags=["pdf"])

# In-memory store for long-running jobs: request_id -> check_url
_pending: dict[str, str] = {}


@router.post("/scan")
async def scan_pdf(file: UploadFile = File(...)):
    """
    Accept a PDF upload, submit to Datalab Marker, poll to completion,
    and return the JSON result (including base64 images).
    """
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are accepted")

    pdf_bytes = await file.read()
    if not pdf_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")

    try:
        check_url = await submit_pdf(pdf_bytes, file.filename)
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail=f"Datalab submission failed: {exc}"
        ) from exc

    # Extract a stable request_id from the check URL (last path segment)
    request_id = check_url.rstrip("/").split("/")[-1]
    _pending[request_id] = check_url

    try:
        result = await poll_until_done(check_url)
    except TimeoutError as exc:
        raise HTTPException(
            status_code=504,
            detail=f"Datalab job timed out. Use GET /pdf/status/{request_id} to check later.",
        ) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    _pending.pop(request_id, None)
    return JSONResponse(content=result)


@router.get("/status/{request_id}")
async def pdf_status(request_id: str):
    """Poll Datalab for a previously submitted PDF job."""
    check_url = _pending.get(request_id)
    if not check_url:
        raise HTTPException(
            status_code=404, detail="Unknown request_id or job already completed"
        )

    import httpx
    import os

    api_key = os.getenv("DATALAB_API_KEY", "")
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.get(check_url, headers={"X-Api-Key": api_key})

    if resp.status_code != 200:
        raise HTTPException(status_code=502, detail=f"Datalab error: {resp.text}")

    data = resp.json()
    if data.get("status") == "complete":
        _pending.pop(request_id, None)

    return JSONResponse(content=data)
