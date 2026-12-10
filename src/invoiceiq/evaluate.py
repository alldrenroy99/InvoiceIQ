"""Measure extraction accuracy against a ground-truth file.

    python -m invoiceiq.evaluate samples --extractor rules
    python -m invoiceiq.evaluate samples --extractor openai --json results.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .extractors import get_extractor
from .pipeline import process_file
from .schema import HEADER_FIELDS, MONEY_FIELDS, DocumentResult


def _same(field: str, predicted, expected) -> bool:
    if expected is None:
        return predicted is None
    if predicted is None:
        return False
    if field in MONEY_FIELDS or isinstance(expected, (int, float)):
        return abs(float(predicted) - float(expected)) <= 0.01
    return str(predicted).strip().casefold() == str(expected).strip().casefold()


def score(result: DocumentResult, truth: dict) -> dict[str, bool]:
    inv = result.invoice
    scores = {
        field: _same(field, getattr(inv, field) if inv else None, truth.get(field))
        for field, _ in HEADER_FIELDS
    }
    expected_items = truth.get("line_items", [])
    got_items = inv.line_items if inv else []
    scores["line_items"] = len(got_items) == len(expected_items) and all(
        _same("amount", g.amount, e["amount"]) and _same("quantity", g.quantity, e["quantity"])
        for g, e in zip(got_items, expected_items, strict=True)
    )
    # Review routing is correct when flagged documents are exactly those with a
    # problem: a vendor error printed on the invoice, or a misread amount.
    money_ok = all(scores[f] for f in MONEY_FIELDS) and scores["line_items"]
    should_flag = bool(truth.get("_has_vendor_error")) or not money_ok
    scores["review_routing"] = (result.status != "verified") == should_flag
    return scores


def evaluate(folder: Path, extractor_name: str, **options) -> dict:
    truth = json.loads((folder / "ground_truth.json").read_text())
    extractor = get_extractor(extractor_name, **options)
    per_doc, field_hits = {}, {}
    for name, expected in truth.items():
        result = process_file(name, (folder / name).read_bytes(), extractor)
        scores = score(result, expected)
        per_doc[name] = {"status": result.status, "seconds": result.elapsed_s, "fields": scores}
        for field, ok in scores.items():
            field_hits.setdefault(field, []).append(ok)

    by_field = {f: round(sum(v) / len(v) * 100, 1) for f, v in field_hits.items()}
    all_scores = [ok for v in field_hits.values() for ok in v]
    return {
        "extractor": extractor_name,
        "documents": len(truth),
        "overall_accuracy": round(sum(all_scores) / len(all_scores) * 100, 1),
        "field_accuracy": by_field,
        "documents_detail": per_doc,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Score extraction against ground_truth.json")
    ap.add_argument("folder", type=Path)
    ap.add_argument("--extractor", default="rules", choices=["rules", "openai", "anthropic"])
    ap.add_argument("--model")
    ap.add_argument("--no-vision", action="store_true")
    ap.add_argument("--json", type=Path, help="also write the full report to this file")
    args = ap.parse_args()

    options = {} if args.extractor == "rules" else {"model": args.model, "use_vision": not args.no_vision}
    report = evaluate(args.folder, args.extractor, **options)

    print(f"\nExtractor: {report['extractor']}   documents: {report['documents']}")
    print(f"Overall field accuracy: {report['overall_accuracy']}%\n")
    for field, pct in report["field_accuracy"].items():
        bar = "#" * int(pct / 5)
        print(f"  {field:<15} {pct:6.1f}%  {bar}")
    if args.json:
        args.json.write_text(json.dumps(report, indent=2))
        print(f"\nFull report: {args.json}")


if __name__ == "__main__":
    main()
