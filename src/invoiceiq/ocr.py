"""Text recognition with Tesseract."""

from __future__ import annotations

import os
from dataclasses import dataclass

import pytesseract
from PIL import Image

from .ingest import Document, preprocess_for_ocr

# psm 6 = "a single uniform block of text": the most reliable mode for
# invoices and receipts, whose rows must stay on one line for parsing.
TESSERACT_CONFIG = os.getenv("TESSERACT_CONFIG", "--oem 3 --psm 6")
TESSERACT_LANG = os.getenv("TESSERACT_LANG", "eng")


@dataclass
class OcrResult:
    text: str
    confidence: float | None  # mean word confidence, 0-100


def ocr_image(image: Image.Image) -> OcrResult:
    prepared = preprocess_for_ocr(image)
    data = pytesseract.image_to_data(
        prepared, lang=TESSERACT_LANG, config=TESSERACT_CONFIG,
        output_type=pytesseract.Output.DICT,
    )
    # Rebuild the text line by line from the same pass (one Tesseract run, not two).
    lines: dict[tuple[int, int, int], list[str]] = {}
    for i, word in enumerate(data["text"]):
        if word.strip():
            key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
            lines.setdefault(key, []).append(word)
    text = "\n".join(" ".join(words) for _, words in sorted(lines.items()))
    confidences = [float(c) for c, w in zip(data["conf"], data["text"], strict=True) if w.strip() and float(c) >= 0]
    mean = round(sum(confidences) / len(confidences), 1) if confidences else None
    return OcrResult(text=text.strip(), confidence=mean)


def read_text(document: Document) -> OcrResult:
    """Use the PDF's own text when it has one; otherwise OCR every page."""
    if document.is_digital:
        return OcrResult(text=document.text_layer or "", confidence=100.0)

    results = [ocr_image(page) for page in document.pages]
    confidences = [r.confidence for r in results if r.confidence is not None]
    return OcrResult(
        text="\n\n".join(r.text for r in results),
        confidence=round(sum(confidences) / len(confidences), 1) if confidences else None,
    )
