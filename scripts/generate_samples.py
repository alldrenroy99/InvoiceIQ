"""Generate realistic sample invoices with known answers.

Creates three kinds of input so every path of the pipeline gets exercised:
  * clean PNG images
  * "scanned" JPGs: slightly rotated, blurred, noisy, low quality
  * digital PDFs with a real text layer
Two invoices deliberately contain a vendor arithmetic mistake, so the demo
shows the validator catching it.

Usage:  python scripts/generate_samples.py --out samples --count 12
"""

from __future__ import annotations

import argparse
import json
import random
from datetime import date, timedelta
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONT_DIR = Path("/usr/share/fonts/truetype/dejavu")
VENDORS = [
    ("Northwind Office Supplies", "88 Harbor Street, Boston, MA 02110"),
    ("Brightline Digital Agency", "12 King's Road, London SW3 4RP"),
    ("Dhaka Tech Solutions Ltd", "House 21, Road 7, Banani, Dhaka 1213"),
    ("Greenleaf Catering Co", "450 Market Street, San Francisco, CA 94105"),
    ("Atlas Logistics GmbH", "Hafenstrasse 19, 20457 Hamburg"),
    ("Summit Cloud Services", "2100 Lakeshore Ave, Chicago, IL 60601"),
]
CUSTOMERS = ["Acme Corporation", "Bluewave Retail", "Orion Health Clinic", "Pioneer Builders", "Nova Learning Center"]
ITEMS = [
    ("Printer paper A4 box", 18.50), ("Wireless mouse", 24.99), ("Website maintenance", 350.00),
    ("Logo design package", 480.00), ("Cloud hosting monthly plan", 129.00), ("Office chair", 189.00),
    ("Lunch catering per person", 14.75), ("Freight handling fee", 95.00), ("SEO audit report", 600.00),
    ("USB-C docking station", 149.90), ("Annual software license", 899.00), ("Consulting hour", 85.00),
    ("Ink cartridge black", 32.40), ("Social media content pack", 275.00), ("Warehouse pallet storage", 42.00),
]
CURRENCIES = ["USD", "USD", "EUR", "GBP", "BDT"]
DATE_FORMATS = ["%B %d, %Y", "%Y-%m-%d", "%d %b %Y"]


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_DIR / ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")), size)


def make_invoice(rng: random.Random, number: int, with_error: bool) -> dict:
    vendor, address = rng.choice(VENDORS)
    issued = date(2026, 1, 1) + timedelta(days=rng.randint(0, 300))
    lines = []
    for desc, price in rng.sample(ITEMS, rng.randint(2, 6)):
        qty = rng.choice([1, 1, 2, 3, 4, 5, 10, 12])
        lines.append({"description": desc, "quantity": qty, "unit_price": price, "amount": round(qty * price, 2)})
    subtotal = round(sum(line["amount"] for line in lines), 2)
    discount = round(subtotal * 0.05, 2) if rng.random() < 0.3 else None
    shipping = rng.choice([None, None, 15.00, 25.00])
    tax_rate = rng.choice([0, 5, 7.5, 10, 15])
    tax = round((subtotal - (discount or 0)) * tax_rate / 100, 2) if tax_rate else None
    total = round(subtotal - (discount or 0) + (shipping or 0) + (tax or 0), 2)
    if with_error:  # the vendor's own typo: printed total is off by 100
        total = round(total + 100, 2)
    return {
        "vendor_name": vendor, "_address": address,
        "invoice_number": f"INV-2026-{number:04d}",
        "invoice_date": issued.isoformat(),
        "due_date": (issued + timedelta(days=rng.choice([15, 30, 45]))).isoformat(),
        "currency": rng.choice(CURRENCIES),
        "bill_to": rng.choice(CUSTOMERS),
        "line_items": lines,
        "subtotal": subtotal, "tax": tax, "_tax_rate": tax_rate,
        "shipping": shipping, "discount": discount, "total": total,
        "_date_format": rng.choice(DATE_FORMATS),
    }


def money(v: float) -> str:
    return f"{v:,.2f}"


def render(inv: dict) -> Image.Image:
    W, H = 1240, 1754
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    navy, gray, dark = (31, 42, 68), (110, 116, 128), (30, 30, 30)

    def fmt(iso: str) -> str:
        return date.fromisoformat(iso).strftime(inv["_date_format"])

    d.rectangle([0, 0, W, 14], fill=navy)
    d.text((90, 90), inv["vendor_name"], font=font(40, True), fill=navy)
    d.text((90, 148), inv["_address"], font=font(22), fill=gray)
    d.text((W - 90, 90), "INVOICE", font=font(46, True), fill=navy, anchor="ra")

    y = 250
    for label, value in [
        ("Invoice No:", inv["invoice_number"]),
        ("Invoice Date:", fmt(inv["invoice_date"])),
        ("Due Date:", fmt(inv["due_date"])),
        ("Currency:", inv["currency"]),
    ]:
        d.text((90, y), label, font=font(24, True), fill=dark)
        d.text((300, y), value, font=font(24), fill=dark)
        y += 42
    d.text((720, 250), "Bill To:", font=font(24, True), fill=dark)
    d.text((720, 292), inv["bill_to"], font=font(24), fill=dark)

    y = 470
    d.rectangle([80, y, W - 80, y + 52], fill=navy)
    cols = [(100, "Description", "la"), (800, "Qty", "ra"), (980, "Unit Price", "ra"), (W - 100, "Amount", "ra")]
    for x, title, anchor in cols:
        d.text((x, y + 13), title, font=font(24, True), fill="white", anchor=anchor)
    y += 70
    for item in inv["line_items"]:
        d.text((100, y), item["description"], font=font(24), fill=dark)
        d.text((800, y), str(item["quantity"]), font=font(24), fill=dark, anchor="ra")
        d.text((980, y), money(item["unit_price"]), font=font(24), fill=dark, anchor="ra")
        d.text((W - 100, y), money(item["amount"]), font=font(24), fill=dark, anchor="ra")
        y += 50
        d.line([80, y - 10, W - 80, y - 10], fill=(225, 228, 233), width=2)

    y += 30
    rows = [("Subtotal:", inv["subtotal"])]
    if inv["discount"]:
        rows.append(("Discount:", -inv["discount"]))
    if inv["shipping"]:
        rows.append(("Shipping:", inv["shipping"]))
    if inv["tax"]:
        rows.append((f"Tax ({inv['_tax_rate']:g}%):", inv["tax"]))
    for label, value in rows:
        d.text((820, y), label, font=font(24), fill=dark)
        d.text((W - 100, y), money(value) if value >= 0 else f"-{money(-value)}", font=font(24), fill=dark, anchor="ra")
        y += 44
    d.line([800, y, W - 80, y], fill=navy, width=3)
    y += 16
    d.text((820, y), "Total:", font=font(28, True), fill=navy)
    d.text((W - 100, y), money(inv["total"]), font=font(28, True), fill=navy, anchor="ra")

    d.text((90, H - 150), "Thank you for your business.", font=font(22), fill=gray)
    d.text((90, H - 112), "Payment by bank transfer within the due date.", font=font(20), fill=gray)
    return img


def scan_effect(img: Image.Image, rng: random.Random) -> Image.Image:
    """Make a clean render look like a phone photo or office scan."""
    img = img.rotate(rng.uniform(-2.5, 2.5), resample=Image.BICUBIC, expand=True, fillcolor=(245, 243, 238))
    img = img.filter(ImageFilter.GaussianBlur(rng.uniform(0.6, 1.1)))
    arr = np.asarray(img).astype(np.int16)
    arr = arr + np.random.default_rng(rng.randint(0, 10_000)).normal(0, 9, arr.shape).astype(np.int16)
    arr = (arr * 0.93 + 8).clip(0, 255).astype(np.uint8)  # slightly gray paper
    return Image.fromarray(arr)


def write_pdf(inv: dict, path: Path) -> None:
    """A digital PDF with a real text layer, like invoices exported from accounting software."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas


    def fmt(iso: str) -> str:
        return date.fromisoformat(iso).strftime(inv["_date_format"])

    c = canvas.Canvas(str(path), pagesize=A4)
    W, H = A4
    c.setFont("Helvetica-Bold", 20)
    c.drawString(50, H - 70, inv["vendor_name"])
    c.setFont("Helvetica", 10)
    c.drawString(50, H - 88, inv["_address"])
    c.setFont("Helvetica-Bold", 22)
    c.drawRightString(W - 50, H - 70, "INVOICE")
    c.setFont("Helvetica", 11)
    y = H - 130
    for label, value in [("Invoice No:", inv["invoice_number"]), ("Invoice Date:", fmt(inv["invoice_date"])),
                         ("Due Date:", fmt(inv["due_date"])), ("Currency:", inv["currency"]),
                         ("Bill To:", inv["bill_to"])]:
        c.drawString(50, y, f"{label} {value}")
        y -= 18
    y -= 20
    c.setFont("Helvetica-Bold", 11)
    c.drawString(50, y, "Description")
    c.drawRightString(380, y, "Qty")
    c.drawRightString(470, y, "Unit Price")
    c.drawRightString(W - 50, y, "Amount")
    c.setFont("Helvetica", 11)
    for item in inv["line_items"]:
        y -= 20
        c.drawString(50, y, item["description"])
        c.drawRightString(380, y, str(item["quantity"]))
        c.drawRightString(470, y, money(item["unit_price"]))
        c.drawRightString(W - 50, y, money(item["amount"]))
    y -= 36
    rows = [("Subtotal:", money(inv["subtotal"]))]
    if inv["discount"]:
        rows.append(("Discount:", f"-{money(inv['discount'])}"))
    if inv["shipping"]:
        rows.append(("Shipping:", money(inv["shipping"])))
    if inv["tax"]:
        rows.append((f"Tax ({inv['_tax_rate']:g}%):", money(inv["tax"])))
    rows.append(("Total:", money(inv["total"])))
    for label, value in rows:
        c.drawString(360, y, label)
        c.drawRightString(W - 50, y, value)
        y -= 18
    c.save()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="samples")
    ap.add_argument("--count", type=int, default=12)
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)
    error_at = {3, 8}
    truth = {}
    for n in range(1, args.count + 1):
        inv = make_invoice(rng, n, with_error=n in error_at)
        kind = ("clean", "scan", "pdf")[n % 3]
        if kind == "pdf":
            name = f"invoice_{n:02d}_digital.pdf"
            write_pdf(inv, out / name)
        elif kind == "scan":
            name = f"invoice_{n:02d}_scan.jpg"
            scan_effect(render(inv), rng).save(out / name, quality=62)
        else:
            name = f"invoice_{n:02d}.png"
            render(inv).save(out / name, optimize=True)
        truth[name] = {k: v for k, v in inv.items() if not k.startswith("_")}
        truth[name]["_has_vendor_error"] = n in error_at
    (out / "ground_truth.json").write_text(json.dumps(truth, indent=2))
    print(f"Wrote {len(truth)} invoices and ground_truth.json to {out}/")


if __name__ == "__main__":
    main()
