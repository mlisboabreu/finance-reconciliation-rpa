from rpa.analysis import find_outliers


def test_flags_only_large_invoice_with_enough_history():
    rows = [(f"A{i}", "S1", 1000) for i in range(4)] + [("A9", "S1", 3001)]
    assert [o["invoice_number"] for o in find_outliers(rows)] == ["A9"]


def test_exactly_three_times_is_not_flagged():
    rows = [(f"A{i}", "S1", 1000) for i in range(4)] + [("A9", "S1", 3000)]
    assert find_outliers(rows) == []


def test_too_little_history_is_ignored():
    assert find_outliers([("A1", "S2", 100), ("A2", "S2", 100), ("A3", "S2", 99999)]) == []
