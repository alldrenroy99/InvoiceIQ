"""Data models shared by every stage of the pipeline."""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

_NUMBER_RE = re.compile(r"-?\d+(?:\.\d+)?")


def parse_amount(value: Any) -> float | None:
    """Turn values such as "$1,234.50", "1.234,50 EUR" or "(45.00)" into floats.

    Returns None for empty or unparseable input instead of raising, because a
    missing number is something the validator should flag, not a crash.
    """
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)

    text = str(value).strip()
    negative = text.startswith("(") and text.endswith(")") or text.startswith("-")
    text = re.sub(r"[^\d.,]", "", text)
    if not text:
        return None

    # Decide which separator is the decimal one: the last of "." or "," wins
    # when it is followed by exactly two digits (European "1.234,50").
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        head, _, tail = text.rpartition(",")
        text = f"{head.replace(',', '')}.{tail}" if len(tail) == 2 else text.replace(",", "")

    match = _NUMBER_RE.search(text)
    if not match:
        return None
    number = float(match.group())
    return -abs(number) if negative else number


class LineItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    description: str = Field("", description="Item or service name as printed")
    quantity: float | None = Field(None, description="Quantity, if printed")
    unit_price: float | None = Field(None, description="Price per unit, if printed")
    amount: float | None = Field(None, description="Line total as printed")

    @field_validator("quantity", "unit_price", "amount", mode="before")
    @classmethod
    def _numbers(cls, v: Any) -> float | None:
        return parse_amount(v)

    @field_validator("description", mode="before")
    @classmethod
    def _text(cls, v: Any) -> str:
        return "" if v is None else str(v).strip()


class Invoice(BaseModel):
    """The fields we extract from an invoice or receipt."""

    model_config = ConfigDict(extra="ignore")

    vendor_name: str | None = Field(None, description="Company that issued the invoice")
    invoice_number: str | None = Field(None, description="Invoice or receipt number")
    invoice_date: str | None = Field(None, description="Issue date in YYYY-MM-DD")
    due_date: str | None = Field(None, description="Payment due date in YYYY-MM-DD")
    currency: str | None = Field(None, description="ISO 4217 code such as USD, EUR, BDT")
    bill_to: str | None = Field(None, description="Customer name the invoice is addressed to")
    line_items: list[LineItem] = Field(default_factory=list)
    subtotal: float | None = Field(None, description="Sum before tax and discount")
    tax: float | None = Field(None, description="Total tax or VAT amount")
    shipping: float | None = Field(None, description="Shipping, delivery or handling charges")
    discount: float | None = Field(None, description="Total discount as a positive number")
    total: float | None = Field(None, description="Amount due / grand total")

    @field_validator("subtotal", "tax", "shipping", "discount", "total", mode="before")
    @classmethod
    def _numbers(cls, v: Any) -> float | None:
        return parse_amount(v)

    @field_validator(
        "vendor_name", "invoice_number", "invoice_date", "due_date", "currency", "bill_to",
        mode="before",
    )
    @classmethod
    def _strings(cls, v: Any) -> str | None:
        if v is None:
            return None
        text = str(v).strip()
        return text or None

    @field_validator("line_items", mode="before")
    @classmethod
    def _items(cls, v: Any) -> Any:
        return v or []


# Header fields in the order they appear in the Excel export and the UI.
HEADER_FIELDS: list[tuple[str, str]] = [
    ("vendor_name", "Vendor"),
    ("invoice_number", "Invoice #"),
    ("invoice_date", "Invoice date"),
    ("due_date", "Due date"),
    ("currency", "Currency"),
    ("bill_to", "Bill to"),
    ("subtotal", "Subtotal"),
    ("tax", "Tax"),
    ("shipping", "Shipping"),
    ("discount", "Discount"),
    ("total", "Total"),
]
MONEY_FIELDS = {"subtotal", "tax", "shipping", "discount", "total"}

Severity = Literal["error", "warning"]
Status = Literal["verified", "needs_review", "failed"]


class Issue(BaseModel):
    field: str = Field(description='Path of the flagged value, e.g. "total" or "line_items[2].amount"')
    message: str
    severity: Severity = "error"


class Check(BaseModel):
    """One reconciliation step, shown as a line on the verification tape."""

    label: str
    detail: str
    ok: bool


class DocumentResult(BaseModel):
    source: str
    status: Status
    invoice: Invoice | None = None
    issues: list[Issue] = Field(default_factory=list)
    checks: list[Check] = Field(default_factory=list)
    extractor: str = ""
    pages: int = 0
    ocr_confidence: float | None = None
    elapsed_s: float = 0.0
    text: str = ""
    error: str | None = None

    @property
    def flagged_fields(self) -> set[str]:
        return {i.field for i in self.issues}
