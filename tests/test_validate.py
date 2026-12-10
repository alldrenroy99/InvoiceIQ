from invoiceiq.validate import status_for, validate


def fields(issues):
    return {i.field for i in issues if i.severity == "error"}


def test_clean_invoice_passes(good_invoice):
    issues = validate(good_invoice)
    assert fields(issues) == set()
    assert status_for(issues) == "verified"


def test_wrong_total_is_flagged(good_invoice):
    good_invoice.total = 175.09
    issues = validate(good_invoice)
    assert "total" in fields(issues)
    assert status_for(issues) == "needs_review"


def test_swapped_digits_are_caught(good_invoice):
    good_invoice.total = 75.90  # 75.09 misread as 75.90
    assert "total" in fields(validate(good_invoice))


def test_rounding_difference_is_tolerated(good_invoice):
    good_invoice.total = 75.10
    assert "total" not in fields(validate(good_invoice))


def test_line_math_is_checked(good_invoice):
    good_invoice.line_items[0].amount = 73.00
    assert "line_items[0].amount" in fields(validate(good_invoice))


def test_subtotal_vs_lines(good_invoice):
    good_invoice.subtotal = 71.99
    assert "subtotal" in fields(validate(good_invoice))


def test_missing_total_is_an_error(good_invoice):
    good_invoice.total = None
    issues = validate(good_invoice)
    assert "total" in fields(issues)


def test_due_before_issue_date(good_invoice):
    good_invoice.due_date = "2026-02-01"
    assert "due_date" in fields(validate(good_invoice))


def test_missing_vendor_is_only_a_warning(good_invoice):
    good_invoice.vendor_name = None
    issues = validate(good_invoice)
    assert any(i.field == "vendor_name" and i.severity == "warning" for i in issues)
    assert status_for(issues) == "verified"


def test_reconcile_explains_each_check(good_invoice):
    from invoiceiq.validate import reconcile

    checks = {c.label: c for c in reconcile(good_invoice)}
    assert all(c.ok for c in checks.values())
    good_invoice.total = 175.09
    total = {c.label: c for c in reconcile(good_invoice)}["Total"]
    assert not total.ok
    assert "difference +100.00" in total.detail
