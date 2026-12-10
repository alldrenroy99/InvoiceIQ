import io
import json

from openpyxl import load_workbook

from invoiceiq import get_extractor, process_batch, process_file, to_excel
from invoiceiq.evaluate import evaluate
from invoiceiq.export import FILL_FLAG
from invoiceiq.schema import Invoice


class FakeExtractor:
    """Stands in for an LLM so the pipeline can be tested without API calls."""

    name, label = "fake", "Fake"

    def __init__(self, invoice: Invoice):
        self.invoice = invoice

    def extract(self, document, text):
        return self.invoice


def test_rule_extractor_on_samples(samples_dir):
    report = evaluate(samples_dir, "rules")
    acc = report["field_accuracy"]
    assert acc["invoice_number"] == 100
    assert acc["total"] >= 80
    assert acc["line_items"] >= 80
    assert acc["review_routing"] == 100  # every vendor mistake and misread is caught


def test_vendor_error_is_routed_to_review(samples_dir):
    truth = json.loads((samples_dir / "ground_truth.json").read_text())
    name = next(n for n, t in truth.items() if t["_has_vendor_error"])
    result = process_file(name, (samples_dir / name).read_bytes(), get_extractor("rules"))
    assert result.status == "needs_review"
    assert "total" in result.flagged_fields


def test_bad_file_fails_without_stopping_the_batch(samples_dir, good_invoice):
    png = next(samples_dir.glob("*.png"))
    results = process_batch(
        [("broken.pdf", b"not a pdf"), ("notes.txt", b"hello"), (png.name, png.read_bytes())],
        FakeExtractor(good_invoice),
    )
    assert [r.status for r in results] == ["failed", "failed", "verified"]
    assert results[1].error and "unsupported" in results[1].error


def test_excel_export_highlights_flagged_cells(samples_dir, good_invoice):
    png = next(samples_dir.glob("*.png"))
    bad = good_invoice.model_copy(deep=True)
    bad.total = 999.99
    results = [
        process_file("good.png", png.read_bytes(), FakeExtractor(good_invoice)),
        process_file("bad.png", png.read_bytes(), FakeExtractor(bad)),
    ]
    wb = load_workbook(io.BytesIO(to_excel(results)))
    assert wb.sheetnames == ["Summary", "Line items", "Review queue", "Report"]

    ws = wb["Summary"]
    headers = [c.value for c in ws[1]]
    total_col = headers.index("Total") + 1
    flag_rgb = FILL_FLAG.fgColor.rgb[-6:]
    assert ws.cell(2, total_col).fill.fgColor.rgb[-6:] != flag_rgb  # good invoice: not flagged
    assert ws.cell(3, total_col).fill.fgColor.rgb[-6:] == flag_rgb  # bad invoice: flagged
    assert ws.cell(3, total_col).comment is not None
    assert wb["Review queue"].max_row >= 2
    assert wb["Line items"].max_row == 1 + 2 * len(good_invoice.line_items)
