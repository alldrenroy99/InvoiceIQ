"""InvoiceIQ: turn invoices, receipts and bank documents into verified Excel data."""

from .export import to_excel
from .extractors import get_extractor
from .pipeline import process_batch, process_file
from .schema import DocumentResult, Invoice, Issue, LineItem

__version__ = "1.0.0"

__all__ = [
    "DocumentResult", "Invoice", "Issue", "LineItem",
    "get_extractor", "process_batch", "process_file", "to_excel",
]
