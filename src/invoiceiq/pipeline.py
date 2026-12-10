"""Run one document, or a batch, through load -> OCR -> extract -> validate."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Iterable

from .extractors import Extractor
from .ingest import load_document
from .ocr import read_text
from .schema import DocumentResult
from .validate import reconcile, status_for, validate

log = logging.getLogger(__name__)


def process_file(name: str, data: bytes, extractor: Extractor) -> DocumentResult:
    started = time.perf_counter()
    pages, confidence, text = 0, None, ""
    try:
        document = load_document(name, data)
        pages = len(document.pages)
        ocr = read_text(document)
        text, confidence = ocr.text, ocr.confidence
        invoice = extractor.extract(document, text)
        issues = validate(invoice)
        return DocumentResult(
            source=name,
            status=status_for(issues),
            invoice=invoice,
            issues=issues,
            checks=reconcile(invoice),
            extractor=extractor.name,
            pages=pages,
            ocr_confidence=confidence,
            elapsed_s=round(time.perf_counter() - started, 2),
            text=text,
        )
    except Exception as exc:  # one bad file must not stop a batch
        log.exception("Failed to process %s", name)
        return DocumentResult(
            source=name,
            status="failed",
            extractor=getattr(extractor, "name", ""),
            pages=pages,
            ocr_confidence=confidence,
            elapsed_s=round(time.perf_counter() - started, 2),
            text=text,
            error=f"{type(exc).__name__}: {exc}",
        )


def process_batch(
    files: Iterable[tuple[str, bytes]],
    extractor: Extractor,
    on_progress: Callable[[int, str], None] | None = None,
) -> list[DocumentResult]:
    results = []
    for index, (name, data) in enumerate(files):
        if on_progress:
            on_progress(index, name)
        results.append(process_file(name, data, extractor))
    return results
