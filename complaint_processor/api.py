"""REST API (FastAPI) for the complaint processing workflow.

Run:  uvicorn complaint_processor.api:app --host 0.0.0.0 --port 8000
Docs: http://localhost:8000/docs   (interactive Swagger UI)

Set API_TOKEN in .env to require an  X-API-Key  header on every endpoint except /health.
"""

from __future__ import annotations

import hmac
import threading
from functools import lru_cache
from typing import Optional

from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from . import __version__
from .exceptions import FileTooLargeError, ProcessingError, UnsupportedFormatError
from .models import ProcessingResult
from .service import ComplaintService, is_valid_doc_id


class TextRequest(BaseModel):
    text: str = Field(..., min_length=10, max_length=200_000, description="Complaint text to process")
    source_name: str = Field("pasted_text", max_length=100)


class BatchSummary(BaseModel):
    total: int
    success: int
    partial: int
    failed: int
    report_url: str = "/api/v1/report"


@lru_cache(maxsize=1)
def get_default_service() -> ComplaintService:
    return ComplaintService()


def create_app(service: Optional[ComplaintService] = None) -> FastAPI:
    """App factory. Tests pass their own service; production uses the one built from .env."""
    app = FastAPI(
        title="AI Customer Complaint & Case Processing API",
        version=__version__,
        description="Extract structured data, draft a customer email and write an internal summary "
        "for customer complaint documents.",
    )
    batch_lock = threading.Lock()

    def svc() -> ComplaintService:
        return service or get_default_service()

    def require_key(x_api_key: Optional[str] = Header(default=None)) -> None:
        token = svc().settings.api_token
        if token and not hmac.compare_digest(x_api_key or "", token):
            raise HTTPException(status_code=401, detail="Missing or invalid X-API-Key header")

    secured = [Depends(require_key)]

    def respond(result: ProcessingResult):
        """200 for SUCCESS/PARTIAL, 422 when the document could not be processed at all."""
        if result.status == "FAILED":
            return JSONResponse(status_code=422, content=result.model_dump(mode="json"))
        return result

    @app.get("/health", tags=["system"])
    def health():
        s = svc()
        return {"status": "ok", "version": __version__, "provider": s.provider, "offline_mock": s.is_offline_mock}

    @app.post("/api/v1/process-text", response_model=ProcessingResult, dependencies=secured, tags=["process"])
    def process_text(body: TextRequest):
        return respond(svc().process_text(body.text, body.source_name))

    @app.post("/api/v1/process-file", response_model=ProcessingResult, dependencies=secured, tags=["process"])
    async def process_file(file: UploadFile = File(..., description=".txt, .pdf or .docx")):
        limit = svc().settings.max_upload_mb * 1024 * 1024
        data = await file.read(limit + 1)  # read at most limit+1 bytes so huge uploads are not buffered
        try:
            result = svc().process_upload(file.filename or "upload", data)
        except UnsupportedFormatError as exc:
            raise HTTPException(status_code=415, detail=str(exc))
        except FileTooLargeError as exc:
            raise HTTPException(status_code=413, detail=str(exc))
        except ProcessingError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        return respond(result)

    @app.post("/api/v1/batch/run", response_model=BatchSummary, dependencies=secured, tags=["batch"])
    def run_batch():
        """Process every file in the server's data folder (long-running for real LLM providers)."""
        if not batch_lock.acquire(blocking=False):
            raise HTTPException(status_code=409, detail="A batch run is already in progress")
        try:
            results = svc().run_batch()
        except ProcessingError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        finally:
            batch_lock.release()
        count = lambda status: sum(r.status == status for r in results)  # noqa: E731
        return BatchSummary(total=len(results), success=count("SUCCESS"), partial=count("PARTIAL"), failed=count("FAILED"))

    @app.get("/api/v1/report", dependencies=secured, tags=["batch"])
    def report(
        limit: int = Query(50, ge=1, le=500),
        offset: int = Query(0, ge=0),
        category: Optional[str] = None,
        case_status: Optional[str] = None,
    ):
        rows = svc().load_report()
        if not rows:
            raise HTTPException(status_code=404, detail="No report yet. Call POST /api/v1/batch/run first.")
        if category:
            rows = [r for r in rows if r["complaint_category"] == category]
        if case_status:
            rows = [r for r in rows if r["case_status"] == case_status]
        return {"total": len(rows), "limit": limit, "offset": offset, "rows": rows[offset: offset + limit]}

    @app.get("/api/v1/cases/{doc_id}", dependencies=secured, tags=["batch"])
    def case(doc_id: str):
        if not is_valid_doc_id(doc_id):
            raise HTTPException(status_code=400, detail="Invalid document id")
        files = svc().read_case_files(doc_id)
        if not any(files.values()):
            raise HTTPException(status_code=404, detail=f"No results for '{doc_id}'")
        return {"doc_id": doc_id, **files}

    @app.get("/api/v1/evaluation", dependencies=secured, tags=["batch"])
    def evaluation():
        try:
            result = svc().evaluate()
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        return {
            "documents_scored": result.documents_scored,
            "documents_total": result.documents_total,
            "field_accuracy": result.field_accuracy,
            "all_fields_accuracy": result.all_fields_accuracy,
            "accuracy_by_format": result.accuracy_by_format,
            "note": "Accuracy against synthetic ground truth; treat as a smoke test, not real-world accuracy.",
        }

    return app


app = create_app()
