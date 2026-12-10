"""Turn results into tables (for the UI) and a formatted Excel workbook."""

from __future__ import annotations

import io
from datetime import datetime

import pandas as pd
from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .schema import HEADER_FIELDS, MONEY_FIELDS, DocumentResult

STATUS_LABELS = {"verified": "Verified", "needs_review": "Needs review", "failed": "Failed"}

NAVY = "1F2A44"
FILL_HEADER = PatternFill("solid", fgColor=NAVY)
FILL_FLAG = PatternFill("solid", fgColor="FFF2B3")
FILL_STATUS = {
    "verified": PatternFill("solid", fgColor="D9F2E3"),
    "needs_review": PatternFill("solid", fgColor="FFE8C7"),
    "failed": PatternFill("solid", fgColor="F9D6D5"),
}
FONT_HEADER = Font(bold=True, color="FFFFFF")
THIN = Border(bottom=Side(style="thin", color="D9DDE3"))
MONEY_FORMAT = "#,##0.00"


# ---------- tables ----------

def summary_frame(results: list[DocumentResult]) -> pd.DataFrame:
    rows = []
    for r in results:
        row = {"File": r.source, "Status": STATUS_LABELS[r.status]}
        for field, label in HEADER_FIELDS:
            row[label] = getattr(r.invoice, field) if r.invoice else None
        row["Items"] = len(r.invoice.line_items) if r.invoice else 0
        row["Issues"] = "; ".join(i.message for i in r.issues) or (r.error or "")
        row["OCR conf."] = r.ocr_confidence
        row["Seconds"] = r.elapsed_s
        rows.append(row)
    return pd.DataFrame(rows)


def items_frame(results: list[DocumentResult]) -> pd.DataFrame:
    rows = []
    for r in results:
        if not r.invoice:
            continue
        for n, item in enumerate(r.invoice.line_items, start=1):
            rows.append({
                "File": r.source,
                "Invoice #": r.invoice.invoice_number,
                "Line": n,
                "Description": item.description,
                "Qty": item.quantity,
                "Unit price": item.unit_price,
                "Amount": item.amount,
            })
    return pd.DataFrame(rows, columns=["File", "Invoice #", "Line", "Description", "Qty", "Unit price", "Amount"])


def issues_frame(results: list[DocumentResult]) -> pd.DataFrame:
    rows = [
        {"File": r.source, "Field": i.field, "Severity": i.severity.title(), "Message": i.message}
        for r in results for i in r.issues
    ]
    rows += [
        {"File": r.source, "Field": "-", "Severity": "Error", "Message": r.error}
        for r in results if r.error
    ]
    return pd.DataFrame(rows, columns=["File", "Field", "Severity", "Message"])


def report(results: list[DocumentResult]) -> dict:
    total = len(results)
    counts = {s: sum(r.status == s for r in results) for s in STATUS_LABELS}
    filled = sum(
        getattr(r.invoice, f) is not None for r in results if r.invoice for f, _ in HEADER_FIELDS
    )
    possible = sum(len(HEADER_FIELDS) for r in results if r.invoice)
    return {
        "documents": total,
        "verified": counts["verified"],
        "needs_review": counts["needs_review"],
        "failed": counts["failed"],
        "verified_rate": round(counts["verified"] / total * 100, 1) if total else 0.0,
        "line_items": sum(len(r.invoice.line_items) for r in results if r.invoice),
        "field_fill_rate": round(filled / possible * 100, 1) if possible else 0.0,
        "seconds": round(sum(r.elapsed_s for r in results), 1),
    }


# ---------- Excel ----------

def to_excel(results: list[DocumentResult]) -> bytes:
    wb = Workbook()
    _summary_sheet(wb.active, results)
    _items_sheet(wb.create_sheet("Line items"), results)
    _issues_sheet(wb.create_sheet("Review queue"), results)
    _report_sheet(wb.create_sheet("Report"), results)
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def _header(ws, labels: list[str]) -> None:
    ws.append(labels)
    for cell in ws[1]:
        cell.fill, cell.font = FILL_HEADER, FONT_HEADER
        cell.alignment = Alignment(vertical="center")
    ws.row_dimensions[1].height = 22
    ws.freeze_panes = "A2"


def _finish(ws, widths: dict[int, int]) -> None:
    for col, width in widths.items():
        ws.column_dimensions[get_column_letter(col)].width = width
    if ws.max_row > 1:
        ws.auto_filter.ref = ws.dimensions
    # Print nicely: landscape, all columns on one page width.
    ws.page_setup.orientation = "landscape"
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.border = THIN


def _flag(cell, messages: list[str]) -> None:
    cell.fill = FILL_FLAG
    cell.comment = Comment("\n".join(messages), "InvoiceIQ", width=320, height=90)


def _summary_sheet(ws, results: list[DocumentResult]) -> None:
    ws.title = "Summary"
    labels = ["File", "Status"] + [label for _, label in HEADER_FIELDS] + ["Items", "Issues"]
    _header(ws, labels)
    for r in results:
        values = [r.source, STATUS_LABELS[r.status]]
        values += [getattr(r.invoice, f) if r.invoice else None for f, _ in HEADER_FIELDS]
        values += [len(r.invoice.line_items) if r.invoice else 0,
                   "; ".join(i.message for i in r.issues) or (r.error or "")]
        ws.append(values)
        row = ws.max_row
        ws.cell(row, 2).fill = FILL_STATUS[r.status]

        by_field: dict[str, list[str]] = {}
        for issue in r.issues:
            by_field.setdefault(issue.field, []).append(issue.message)
        for col, (field, _) in enumerate(HEADER_FIELDS, start=3):
            cell = ws.cell(row, col)
            if field in MONEY_FIELDS:
                cell.number_format = MONEY_FORMAT
            if field in by_field:
                _flag(cell, by_field[field])
        for cell in ws[row]:
            cell.alignment = Alignment(vertical="top")
        ws.cell(row, len(labels)).alignment = Alignment(wrap_text=True, vertical="top")
    _finish(ws, {1: 26, 2: 14, 3: 24, 4: 16, 5: 13, 6: 13, 7: 10, 8: 22,
                 **{c: 12 for c in range(9, 14)}, 14: 8, 15: 60})


def _items_sheet(ws, results: list[DocumentResult]) -> None:
    labels = ["File", "Invoice #", "Line", "Description", "Qty", "Unit price", "Amount"]
    _header(ws, labels)
    for r in results:
        if not r.invoice:
            continue
        by_field = {}
        for issue in r.issues:
            by_field.setdefault(issue.field, []).append(issue.message)
        for n, item in enumerate(r.invoice.line_items):
            ws.append([r.source, r.invoice.invoice_number, n + 1, item.description,
                       item.quantity, item.unit_price, item.amount])
            row = ws.max_row
            ws.cell(row, 6).number_format = ws.cell(row, 7).number_format = MONEY_FORMAT
            if f"line_items[{n}].amount" in by_field:
                _flag(ws.cell(row, 7), by_field[f"line_items[{n}].amount"])
    _finish(ws, {1: 26, 2: 16, 3: 7, 4: 42, 5: 8, 6: 13, 7: 13})


def _issues_sheet(ws, results: list[DocumentResult]) -> None:
    frame = issues_frame(results)
    _header(ws, list(frame.columns))
    for values in frame.itertuples(index=False):
        ws.append(list(values))
        fill = FILL_STATUS["failed"] if values.Severity == "Error" else FILL_FLAG
        ws.cell(ws.max_row, 3).fill = fill
    _finish(ws, {1: 26, 2: 22, 3: 11, 4: 80})


def _report_sheet(ws, results: list[DocumentResult]) -> None:
    stats = report(results)
    ws.append(["InvoiceIQ extraction report"])
    ws["A1"].font = Font(bold=True, size=14, color=NAVY)
    ws.append([f"Generated {datetime.now():%Y-%m-%d %H:%M}"])
    ws["A2"].font = Font(italic=True, color="6B7280")
    ws.append([])
    rows = [
        ("Documents processed", stats["documents"]),
        ("Verified (all checks passed)", stats["verified"]),
        ("Needs review", stats["needs_review"]),
        ("Failed", stats["failed"]),
        ("Verification rate", stats["verified_rate"] / 100),
        ("Header fields filled", stats["field_fill_rate"] / 100),
        ("Line items extracted", stats["line_items"]),
        ("Processing time (s)", stats["seconds"]),
    ]
    for label, value in rows:
        ws.append([label, value])
        ws.cell(ws.max_row, 1).font = Font(bold=True)
    for row in (8, 9):
        ws.cell(row, 2).number_format = "0.0%"
    ws.column_dimensions["A"].width = 32
    ws.column_dimensions["B"].width = 16
