"""A rule-based baseline extractor.

It needs no API key, so the app works offline and in demos, and it gives a
baseline to measure the LLM extractors against. It handles common invoice
layouts; unusual layouts are what the LLM extractors are for.
"""

from __future__ import annotations

import re

from dateutil import parser as dateparser

from ..ingest import Document
from ..schema import Invoice, LineItem, parse_amount

MONEY = r"[-(]?[$€£৳₹]?\s?\d[\d,]*\.\d{2}\)?"
CURRENCY_SYMBOLS = {"$": "USD", "€": "EUR", "£": "GBP", "৳": "BDT", "₹": "INR"}
CURRENCY_CODES = ("USD", "EUR", "GBP", "BDT", "INR", "AUD", "CAD", "AED", "SAR", "PKR")

_LABELLED = {
    "invoice_number": r"(?:invoice|inv|receipt|bill)[ \t]*(?:no\.?|number|num|#)[ \t]*[:#.]?[ \t]*([A-Z0-9][A-Z0-9\-/]{2,})",
    "invoice_date": r"(?:invoice[ \t]*date|date[ \t]*of[ \t]*issue|issue[ \t]*date|date)[ \t]*[:.]?[ \t]*([0-9A-Za-z ,./\-]{6,20}\d)",
    "due_date": r"(?:due[ \t]*date|payment[ \t]*due|due)[ \t]*[:.]?[ \t]*([0-9A-Za-z ,./\-]{6,20}\d)",
    "bill_to": r"(?:bill(?:ed)?[ \t]*to|customer|sold[ \t]*to)[ \t]*[:.]?[ \t]*([^\n]{2,60})",
}
_TOTALS = {
    "subtotal": r"sub\s*-?\s*total",
    "tax": r"(?:tax|vat|gst)(?:\s*\(?\d+(?:\.\d+)?\s*%\)?)?",
    "shipping": r"(?:shipping|delivery|freight|handling)(?:\s*(?:charges?|fee))?",
    "discount": r"discount",
    "total": r"(?:grand\s*total|total\s*due|amount\s*due|balance\s*due|total)",
}
# OCR sometimes misreads money as "7,775 66" (space for the decimal point).
MONEY_LOOSE = r"[-(]?[$€£৳₹]?\s?\d[\d,]*[.\s]\d{2}\)?"
# The quantity may be misread as a stray letter ("p" for "1"); it is then
# recomputed from amount / unit price.
_ITEM_ROW = re.compile(
    rf"^(?P<desc>[A-Za-z].*?)(?:\s+(?P<qty>\d+(?:\.\d+)?|[^\s\d]{{1,2}}))?\s+(?P<price>{MONEY})\s+(?P<amount>{MONEY})\s*$"
)
_SKIP_VENDOR = re.compile(r"^(invoice|receipt|tax invoice|bill|page \d)", re.I)
_DOC_TITLE = re.compile(r"\b(tax\s+)?(invoice|receipt)\b\s*$", re.I)


class RuleBasedExtractor:
    name = "rules"
    label = "Rule-based (offline, no API key)"

    def extract(self, document: Document, text: str) -> Invoice:
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        fields: dict = {}

        for key, pattern in _LABELLED.items():
            match = re.search(pattern, text, re.I)
            if match:
                fields[key] = match.group(1).strip()

        for key in ("invoice_date", "due_date"):
            if key in fields:
                fields[key] = _iso_date(fields[key])

        fields["vendor_name"] = _vendor(lines)
        fields["currency"] = _currency(text)
        fields.update(_totals(lines))
        fields["line_items"] = _line_items(lines)
        return Invoice.model_validate(fields)


def _vendor(lines: list[str]) -> str | None:
    """The issuer is usually the first real line, often sharing it with the word INVOICE."""
    for line in lines[:8]:
        words = line.split()
        if len(words) > 8 or "|" in line:  # long runs of short tokens are OCR noise from graphics
            continue
        if sum(ch.isalpha() for ch in line) < 0.6 * len(line.replace(" ", "")):
            continue
        name = _DOC_TITLE.sub("", line).strip(" :-")
        if len(name) > 2 and not _SKIP_VENDOR.match(name):
            return name
    return None


def _iso_date(raw: str) -> str | None:
    try:
        return dateparser.parse(raw, fuzzy=True, dayfirst=False).date().isoformat()
    except (ValueError, OverflowError):
        return None


def _currency(text: str) -> str | None:
    for code in CURRENCY_CODES:
        if re.search(rf"\b{code}\b", text):
            return code
    for symbol, code in CURRENCY_SYMBOLS.items():
        if symbol in text:
            return code
    return None


def _totals(lines: list[str]) -> dict:
    """Read the totals block: lines that are just a label and one amount."""
    found: dict = {}
    # Walk bottom-up: the totals block sits at the end of the document.
    for line in reversed(lines):
        lowered = line.lower()
        for key in ("subtotal", "shipping", "discount", "tax", "total"):
            if key in found:
                continue
            match = re.match(rf"^\s*{_TOTALS[key]}\s*(?:\([^)]*\))?\s*:?\s*(?P<amt>{MONEY_LOOSE})\s*$", lowered)
            if not match or (key == "total" and lowered.lstrip().startswith("sub")):
                continue
            raw = re.sub(r"\s(\d{2})\)?$", r".\1", match["amt"].strip())
            value = parse_amount(raw)
            found[key] = abs(value) if key == "discount" and value is not None else value
            break
    return found


def _line_items(lines: list[str]) -> list[LineItem]:
    items = []
    for line in lines:
        if re.match(rf"^\s*(?:{'|'.join(_TOTALS.values())})\s*(?:\([^)]*\))?\s*:", line, re.I):
            continue  # "Subtotal: ...", "Tax (5%): ..." are totals, not items
        match = _ITEM_ROW.match(line)
        if not match:
            continue
        price, amount = parse_amount(match["price"]), parse_amount(match["amount"])
        qty = parse_amount(match["qty"]) if match["qty"] and match["qty"][0].isdigit() else None
        if qty is None and price:
            ratio = amount / price
            qty = round(ratio) if abs(ratio - round(ratio)) < 0.01 else None
        items.append(LineItem(description=match["desc"], quantity=qty, unit_price=price, amount=amount))
    return items
