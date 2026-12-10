import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from invoiceiq.schema import Invoice, LineItem  # noqa: E402


@pytest.fixture
def good_invoice() -> Invoice:
    return Invoice(
        vendor_name="Northwind Office Supplies",
        invoice_number="INV-2026-0001",
        invoice_date="2026-03-01",
        due_date="2026-03-31",
        currency="USD",
        line_items=[
            LineItem(description="Paper", quantity=2, unit_price=18.50, amount=37.00),
            LineItem(description="Mouse", quantity=1, unit_price=24.99, amount=24.99),
        ],
        subtotal=61.99,
        tax=6.20,
        shipping=10.00,
        discount=3.10,
        total=75.09,
    )


@pytest.fixture(scope="session")
def samples_dir(tmp_path_factory) -> Path:
    """Generate a small fresh sample set so tests never depend on committed files."""
    import subprocess

    out = tmp_path_factory.mktemp("samples")
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "generate_samples.py"), "--out", str(out), "--count", "6"],
        check=True, capture_output=True,
    )
    return out
