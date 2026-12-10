import pytest

from invoiceiq.schema import Invoice, parse_amount


@pytest.mark.parametrize("raw, expected", [
    ("$1,234.50", 1234.50),
    ("1.234,50 EUR", 1234.50),
    ("12,50", 12.50),
    ("1,234", 1234.0),
    ("(45.00)", -45.0),
    ("-3.10", -3.10),
    ("৳ 2,000.00", 2000.0),
    (99, 99.0),
    ("", None),
    (None, None),
    ("n/a", None),
])
def test_parse_amount(raw, expected):
    assert parse_amount(raw) == expected


def test_invoice_coerces_strings_from_llm_output():
    inv = Invoice.model_validate({
        "vendor_name": "  Acme  ", "total": "$1,000.00",
        "line_items": [{"description": "Item", "quantity": "2", "unit_price": "500", "amount": "1,000.00"}],
        "unexpected_field": "ignored",
    })
    assert inv.vendor_name == "Acme"
    assert inv.total == 1000.0
    assert inv.line_items[0].quantity == 2.0


def test_empty_strings_become_none():
    inv = Invoice.model_validate({"invoice_number": "", "line_items": None})
    assert inv.invoice_number is None
    assert inv.line_items == []
