"""Command line:  invoiceiq samples/ -o export.xlsx --extractor rules"""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

from .export import report, to_excel
from .extractors import EXTRACTORS, get_extractor
from .ingest import SUPPORTED_EXTENSIONS
from .pipeline import process_batch

ICONS = {"verified": "OK    ", "needs_review": "REVIEW", "failed": "FAILED"}


def collect(paths: list[Path]) -> list[Path]:
    files = []
    for path in paths:
        if path.is_dir():
            files += sorted(p for p in path.iterdir() if p.suffix.lower() in SUPPORTED_EXTENSIONS)
        elif path.suffix.lower() in SUPPORTED_EXTENSIONS:
            files.append(path)
    return files


def main() -> None:
    ap = argparse.ArgumentParser(prog="invoiceiq", description="Extract invoices to a verified Excel file.")
    ap.add_argument("inputs", nargs="+", type=Path, help="files or folders")
    ap.add_argument("-o", "--output", type=Path, default=Path("invoiceiq_export.xlsx"))
    ap.add_argument("--extractor", choices=list(EXTRACTORS), default="rules")
    ap.add_argument("--model")
    ap.add_argument("--no-vision", action="store_true")
    ap.add_argument("--json", type=Path, help="also write results as JSON")
    args = ap.parse_args()
    logging.basicConfig(level=logging.WARNING)

    files = collect(args.inputs)
    if not files:
        ap.error("no supported files found")

    options = {} if args.extractor == "rules" else {"model": args.model, "use_vision": not args.no_vision}
    extractor = get_extractor(args.extractor, **options)
    results = process_batch(
        ((p.name, p.read_bytes()) for p in files), extractor,
        on_progress=lambda i, name: print(f"[{i + 1}/{len(files)}] {name}", flush=True),
    )

    print()
    for r in results:
        detail = "; ".join(i.message for i in r.issues if i.severity == "error") or r.error or ""
        print(f"  {ICONS[r.status]}  {r.source:<32} {detail}")

    args.output.write_bytes(to_excel(results))
    if args.json:
        args.json.write_text(json.dumps([r.model_dump() for r in results], indent=2))
    stats = report(results)
    print(f"\n{stats['verified']}/{stats['documents']} verified, {stats['needs_review']} need review, "
          f"{stats['failed']} failed, {stats['seconds']}s. Excel: {args.output}")


if __name__ == "__main__":
    main()
