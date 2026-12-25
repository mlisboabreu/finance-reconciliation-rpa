import pytest

from rpa import validate


@pytest.mark.parametrize("text,cents", [("10", 1000), ("10.5", 1050), ("1234,56", 123456), ("0.01", 1), (" 99.99 ", 9999)])
def test_amount_ok(text, cents):
    assert validate.parse_amount(text) == cents


@pytest.mark.parametrize("text", ["", "abc", "-5", "0", "0.00", "1.234,56", "1,234.56", "10.999", "1e3"])
def test_amount_rejected(text):
    with pytest.raises(ValueError):
        validate.parse_amount(text)


def test_date_rules():
    assert validate.parse_date("2026-02-28") == "2026-02-28"
    for bad in ["2026-02-30", "28/02/2026", "", "2026-13-01"]:
        with pytest.raises(ValueError):
            validate.parse_date(bad)


def good_invoice(**over):
    row = {"invoice_number": "INV-1", "supplier": "Acme", "issue_date": "2026-11-01", "due_date": "2026-12-01", "amount": "10.00"}
    row.update(over)
    return row


def test_invoice_ok():
    clean, err = validate.invoice_row(good_invoice())
    assert err is None and clean["amount_cents"] == 1000


@pytest.mark.parametrize("field,value,fragment", [
    ("invoice_number", "", "empty"),
    ("invoice_number", "INV 1; DROP", "may only contain"),
    ("supplier", "   ", "empty"),
    ("due_date", "2026-10-01", "before issue_date"),
    ("amount", "0", "greater than zero"),
    ("issue_date", "x", "invalid date"),
])
def test_invoice_rejected(field, value, fragment):
    clean, err = validate.invoice_row(good_invoice(**{field: value}))
    assert clean is None and fragment in err


def test_bank_row():
    clean, err = validate.bank_row({"payment_date": "2026-12-05", "reference": "INV-1", "amount": "10,00", "description": "x"})
    assert err is None and clean["amount_cents"] == 1000
    clean, err = validate.bank_row({"payment_date": "2026-12-05", "reference": "", "amount": "10", "description": "x"})
    assert clean is None and "reference" in err
