"""Load PDFs and images into page images, and clean them up for OCR."""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp"}
SUPPORTED_EXTENSIONS = IMAGE_EXTENSIONS | {".pdf"}
MAX_PAGES = 10
PDF_RENDER_SCALE = 2.5  # ~180 dpi: sharp enough for OCR, small enough to be fast


class UnsupportedFileError(ValueError):
    pass


@dataclass
class Document:
    name: str
    pages: list[Image.Image] = field(default_factory=list)
    text_layer: str | None = None  # embedded text of a digital PDF, when present

    @property
    def is_digital(self) -> bool:
        return bool(self.text_layer and len(self.text_layer.strip()) > 40)


def load_document(name: str, data: bytes) -> Document:
    suffix = Path(name).suffix.lower()
    if suffix == ".pdf":
        return _load_pdf(name, data)
    if suffix in IMAGE_EXTENSIONS:
        image = Image.open(io.BytesIO(data))
        image = ImageOps.exif_transpose(image).convert("RGB")
        return Document(name=name, pages=[image])
    raise UnsupportedFileError(
        f"{name}: unsupported file type. Use one of {', '.join(sorted(SUPPORTED_EXTENSIONS))}"
    )


def load_path(path: str | Path) -> Document:
    path = Path(path)
    return load_document(path.name, path.read_bytes())


def _load_pdf(name: str, data: bytes) -> Document:
    import pdfplumber
    import pypdfium2 as pdfium

    text_parts: list[str] = []
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        for page in pdf.pages[:MAX_PAGES]:
            text_parts.append(page.extract_text() or "")

    pdf = pdfium.PdfDocument(data)
    pages = [
        pdf[i].render(scale=PDF_RENDER_SCALE).to_pil().convert("RGB")
        for i in range(min(len(pdf), MAX_PAGES))
    ]
    pdf.close()
    return Document(name=name, pages=pages, text_layer="\n".join(text_parts).strip() or None)


def preprocess_for_ocr(image: Image.Image) -> Image.Image:
    """Grayscale, upscale small images, remove speckle noise and straighten skew."""
    gray = cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2GRAY)

    width = gray.shape[1]
    if width < 1400:
        factor = 1400 / width
        gray = cv2.resize(gray, None, fx=factor, fy=factor, interpolation=cv2.INTER_CUBIC)

    gray = cv2.medianBlur(gray, 3)
    gray = _deskew(gray)
    return Image.fromarray(gray)


def _deskew(gray: np.ndarray) -> np.ndarray:
    """Rotate the page so text lines are horizontal (handles phone photos and scans)."""
    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    # Join characters into line blobs so the angle reflects text lines, not glyphs.
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (25, 1))
    lines = cv2.dilate(binary, kernel, iterations=1)
    contours, _ = cv2.findContours(lines, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    angles = []
    for contour in contours:
        (_, _), (w, h), angle = cv2.minAreaRect(contour)
        if max(w, h) < 80:  # ignore dots and small marks
            continue
        if w < h:
            angle -= 90
        if angle > 45:
            angle -= 90
        elif angle < -45:
            angle += 90
        angles.append(angle)

    if not angles:
        return gray
    angle = float(np.median(angles))
    if abs(angle) < 0.3 or abs(angle) > 15:
        return gray

    h, w = gray.shape
    matrix = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    return cv2.warpAffine(gray, matrix, (w, h), flags=cv2.INTER_CUBIC, borderValue=255)
