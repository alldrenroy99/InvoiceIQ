"""Business-rule checks that catch extraction mistakes before they reach a spreadsheet.

An LLM can misread a digit and still sound confident. Arithmetic does not
lie: if the line items do not add up to the subtotal, or subtotal + tax -
discount is not the total, something was misread and a person should look.
"""

from __future__ import annotations

from datetime import date

from .schema import Check, Invoice, Issue, Status

REQUIRED = {
    "total": "error",
    "vendor_name": "warning",
    "invoice_date": "warning",
    "invoice_number": "warning",
}


def tolerance(amount: float | None) -> float:
    """Allow only rounding differences: 5 cents, or 0.02% on very large amounts.

    Kept tight on purpose: a swapped or misread digit (7,757 vs 7,775) must fail.
    """
    return max(0.05, abs(amount or 0) * 0.0002)


def validate(invoice: Invoice) -> list[Issue]:
    issues: list[Issue] = []

    for field, severity in REQUIRED.items():
        if getattr(invoice, field) in (None, ""):
            issues.append(Issue(field=field, severity=severity, message="Missing value"))

    for field in ("subtotal", "tax", "shipping", "discount", "total"):
        value = getattr(invoice, field)
        if value is not None and value < 0:
            issues.append(Issue(field=field, message=f"Negative amount ({value:,.2f})"))

    issues += _check_dates(invoice)
    issues += _check_lines(invoice)
    issues += _check_totals(invoice)
    return issues


def status_for(issues: list[Issue]) -> Status:
    return "needs_review" if any(i.severity == "error" for i in issues) else "verified"


def _parse(value: str | None) -> date | None:
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        return None


def _check_dates(invoice: Invoice) -> list[Issue]:
    issues = []
    issued, due = _parse(invoice.invoice_date), _parse(invoice.due_date)
    for field, raw, parsed in (("invoice_date", invoice.invoice_date, issued), ("due_date", invoice.due_date, due)):
        if raw and not parsed:
            issues.append(Issue(field=field, severity="warning", message=f"Unrecognised date '{raw}'"))
    if issued and due and due < issued:
        issues.append(Issue(field="due_date", message="Due date is before the invoice date"))
    if issued and issued > date.today():
        issues.append(Issue(field="invoice_date", severity="warning", message="Invoice date is in the future"))
    return issues


def _check_lines(invoice: Invoice) -> list[Issue]:
    issues = []
    for i, item in enumerate(invoice.line_items):
        if item.quantity is not None and item.unit_price is not None and item.amount is not None:
            expected = round(item.quantity * item.unit_price, 2)
            if abs(expected - item.amount) > tolerance(item.amount):
                issues.append(Issue(
                    field=f"line_items[{i}].amount",
                    message=f"{item.quantity:g} x {item.unit_price:,.2f} = {expected:,.2f}, "
                            f"but the line shows {item.amount:,.2f}",
                ))
        if item.amount is None:
            issues.append(Issue(field=f"line_items[{i}].amount", severity="warning", message="Line amount missing"))
    return issues


def _check_totals(invoice: Invoice) -> list[Issue]:
    issues = []
    amounts = [item.amount for item in invoice.line_items]
    lines_sum = round(sum(a for a in amounts if a is not None), 2) if amounts and None not in amounts else None
    tax, shipping, discount = invoice.tax or 0.0, invoice.shipping or 0.0, invoice.discount or 0.0

    if (
        lines_sum is not None
        and invoice.subtotal is not None
        and abs(lines_sum - invoice.subtotal) > tolerance(invoice.subtotal)
    ):
        issues.append(Issue(
            field="subtotal",
            message=f"Line items add up to {lines_sum:,.2f}, but the subtotal is {invoice.subtotal:,.2f}",
        ))

    base = invoice.subtotal if invoice.subtotal is not None else lines_sum
    if base is not None and invoice.total is not None:
        expected = round(base + tax + shipping - discount, 2)
        if abs(expected - invoice.total) > tolerance(invoice.total):
            parts = f"{base:,.2f}"
            parts += f" + tax {tax:,.2f}" if tax else ""
            parts += f" + shipping {shipping:,.2f}" if shipping else ""
            parts += f" - discount {discount:,.2f}" if discount else ""
            issues.append(Issue(
                field="total",
                message=f"{parts} = {expected:,.2f}, but the total is {invoice.total:,.2f}",
            ))
    return issues


def reconcile(invoice: Invoice) -> list[Check]:
    """The arithmetic behind the verdict, step by step, for display.

    `validate` decides; this explains, including the checks that passed.
    """
    checks: list[Check] = []
    lines = invoice.line_items
    complete = [i for i in lines if None not in (i.quantity, i.unit_price, i.amount)]
    if complete:
        bad = [i for i in complete if abs(round(i.quantity * i.unit_price, 2) - i.amount) > tolerance(i.amount)]
        checks.append(Check(
            label="Line math",
            detail=f"{len(complete) - len(bad)} of {len(complete)} lines: qty x price = amount",
            ok=not bad,
        ))

    amounts = [i.amount for i in lines]
    lines_sum = round(sum(amounts), 2) if amounts and None not in amounts else None
    if lines_sum is not None and invoice.subtotal is not None:
        checks.append(Check(
            label="Lines = subtotal",
            detail=f"{lines_sum:,.2f} = {invoice.subtotal:,.2f}",
            ok=abs(lines_sum - invoice.subtotal) <= tolerance(invoice.subtotal),
        ))

    base = invoice.subtotal if invoice.subtotal is not None else lines_sum
    if base is not None and invoice.total is not None:
        parts = [f"{base:,.2f}"]
        expected = base
        for name, value, sign in (("tax", invoice.tax, 1), ("shipping", invoice.shipping, 1),
                                  ("discount", invoice.discount, -1)):
            if value:
                parts.append(f"{'+' if sign > 0 else '-'} {value:,.2f} {name}")
                expected += sign * value
        expected = round(expected, 2)
        ok = abs(expected - invoice.total) <= tolerance(invoice.total)
        detail = " ".join(parts) + f" = {expected:,.2f}"
        if not ok:
            detail += f"; printed {invoice.total:,.2f}, difference {invoice.total - expected:+,.2f}"
        checks.append(Check(label="Total", detail=detail, ok=ok))

    issued, due = _parse(invoice.invoice_date), _parse(invoice.due_date)
    if issued and due:
        checks.append(Check(label="Dates", detail=f"due {due} after issue {issued}", ok=due >= issued))
    return checks
