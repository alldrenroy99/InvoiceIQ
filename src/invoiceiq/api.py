"""REST API and web interface.

    uvicorn invoiceiq.api:app --reload        # web app at http://localhost:8000
    curl -F "files=@invoice.pdf" -F "extractor=rules" http://localhost:8000/v1/extract
"""

from __future__ import annotations

import io
import os
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import __version__
from .export import report, to_excel
from .extractors import EXTRACTORS, ExtractionError, get_extractor
from .ingest import SUPPORTED_EXTENSIONS, UnsupportedFileError, load_document
from .pipeline import process_file
from .schema import DocumentResult

MAX_FILES = 50
MAX_BYTES = 20 * 1024 * 1024
WEB_DIR = Path(__file__).parent / "web"
SAMPLES_DIR = Path(os.getenv("INVOICEIQ_SAMPLES", Path(__file__).resolve().parents[2] / "samples"))
KEY_ENV = {"openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY"}

app = FastAPI(
    title="InvoiceIQ API",
    version=__version__,
    description="Extract verified data from invoices, receipts and PDFs.",
)
app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")


async def _run(files: list[UploadFile], extractor: str, model: str | None, use_vision: bool) -> list[DocumentResult]:
    if extractor not in EXTRACTORS:
        raise HTTPException(400, f"extractor must be one of {list(EXTRACTORS)}")
    if not files or len(files) > MAX_FILES:
        raise HTTPException(400, f"Send between 1 and {MAX_FILES} files")
    try:
        options = {} if extractor == "rules" else {"model": model, "use_vision": use_vision}
        engine = get_extractor(extractor, **options)  # API keys come from server env vars
    except ExtractionError as exc:
        raise HTTPException(400, str(exc)) from exc

    results = []
    for upload in files:
        data = await upload.read()
        if len(data) > MAX_BYTES:
            raise HTTPException(413, f"{upload.filename} is larger than {MAX_BYTES // 2**20} MB")
        results.append(process_file(upload.filename or "upload", data, engine))
    return results


# ---------- web interface ----------

@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "version": __version__,
        "extractors": list(EXTRACTORS),
        # Which engines can run right now (LLM engines need a server-side key).
        "available": {name: name == "rules" or bool(os.getenv(KEY_ENV[name])) for name in EXTRACTORS},
    }


@app.get("/v1/samples")
def list_samples() -> list[str]:
    if not SAMPLES_DIR.is_dir():
        return []
    return sorted(p.name for p in SAMPLES_DIR.iterdir() if p.suffix.lower() in SUPPORTED_EXTENSIONS)


@app.get("/v1/samples/{name}")
def get_sample(name: str) -> FileResponse:
    if name not in list_samples():  # also blocks path traversal
        raise HTTPException(404, "No such sample")
    return FileResponse(SAMPLES_DIR / name)


@app.post("/v1/preview")
async def preview(file: UploadFile = File(...)) -> Response:
    """First page as a PNG, so the browser can show PDFs and TIFFs."""
    data = await file.read()
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "File too large")
    try:
        page = load_document(file.filename or "upload", data).pages[0]
    except (UnsupportedFileError, IndexError) as exc:
        raise HTTPException(400, str(exc) or "Empty document") from exc
    except Exception as exc:  # unreadable file
        raise HTTPException(400, f"Could not read {file.filename}") from exc
    page.thumbnail((1400, 1400))
    buffer = io.BytesIO()
    page.save(buffer, format="PNG", optimize=True)
    return Response(buffer.getvalue(), media_type="image/png", headers={"Cache-Control": "max-age=600"})


# ---------- extraction ----------

@app.post("/v1/extract")
async def extract(
    files: list[UploadFile] = File(...),
    extractor: str = Form("rules"),
    model: str | None = Form(None),
    use_vision: bool = Form(True),
    include_text: bool = Form(False),
) -> dict:
    results = await _run(files, extractor, model, use_vision)
    exclude = None if include_text else {"text"}
    return {"report": report(results), "documents": [r.model_dump(exclude=exclude) for r in results]}


def _xlsx(results: list[DocumentResult]) -> StreamingResponse:
    return StreamingResponse(
        io.BytesIO(to_excel(results)),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="invoiceiq_export.xlsx"'},
    )


@app.post("/v1/extract/excel")
async def extract_excel(
    files: list[UploadFile] = File(...),
    extractor: str = Form("rules"),
    model: str | None = Form(None),
    use_vision: bool = Form(True),
) -> StreamingResponse:
    return _xlsx(await _run(files, extractor, model, use_vision))


@app.post("/v1/export/excel")
def export_excel(results: list[DocumentResult]) -> StreamingResponse:
    """Build the workbook from results already extracted (no re-processing)."""
    if not results:
        raise HTTPException(400, "No results to export")
    return _xlsx(results)
