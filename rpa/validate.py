"""Row validation. Each function returns (clean_row, error_message); exactly one of them is None."""
import re
from datetime import date
from decimal import Decimal, InvalidOperation

INVOICE_COLUMNS = ["invoice_number", "supplier", "issue_date", "due_date", "amount"]
BANK_COLUMNS = ["payment_date", "reference", "amount", "description"]

_NUMBER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9\-/]{0,29}$")


def parse_amount(text: str) -> int:
    """'1234.56' or '1234,56' -> 123456 cents. Thousands separators are rejected on purpose (ambiguous)."""
    t = text.strip().replace(",", ".")
    if not re.fullmatch(r"\d+(\.\d{1,2})?", t):
        raise ValueError("amount must look like 1234.56 or 1234,56")
    cents = int((Decimal(t) * 100).to_integral_value())
    if cents <= 0:
        raise ValueError("amount must be greater than zero")
    return cents


def parse_date(text: str) -> str:
    try:
        return date.fromisoformat(text.strip()).isoformat()
    except ValueError:
        raise ValueError(f"invalid date '{text}' (use YYYY-MM-DD)") from None


def _text(value: str, field: str, max_len: int = 120) -> str:
    v = (value or "").strip()
    if not v:
        raise ValueError(f"{field} is empty")
    if len(v) > max_len:
        raise ValueError(f"{field} is longer than {max_len} characters")
    return v


def invoice_row(row: dict):
    try:
        number = _text(row["invoice_number"], "invoice_number")
        if not _NUMBER.match(number):
            raise ValueError("invoice_number may only contain letters, digits, '-' and '/'")
        issue = parse_date(row["issue_date"])
        due = parse_date(row["due_date"])
        if due < issue:
            raise ValueError("due_date is before issue_date")
        clean = {
            "invoice_number": number,
            "supplier": _text(row["supplier"], "supplier"),
            "issue_date": issue,
            "due_date": due,
            "amount_cents": parse_amount(row["amount"] or ""),
        }
        return clean, None
    except (ValueError, InvalidOperation, AttributeError) as e:
        return None, str(e)


def bank_row(row: dict):
    try:
        clean = {
            "payment_date": parse_date(row["payment_date"]),
            "reference": _text(row["reference"], "reference", 30),
            "amount_cents": parse_amount(row["amount"] or ""),
            "description": _text(row["description"], "description", 200),
        }
        return clean, None
    except (ValueError, InvalidOperation, AttributeError) as e:
        return None, str(e)
