from decimal import Decimal

from receipt_scanner import local


def box(x, y, text):
    return ([[x, y], [x + 40, y], [x + 40, y + 20], [x, y + 20]], text, 0.96)


def test_sort_receipt_columns(monkeypatch):
    items = [
        box(200, 55, "-19,90 EUR"),
        box(0, 20, "SUBTOTAL"),
        box(0, 50, "TOTAL"),
        box(190, 18, "8,00"),
    ]
    monkeypatch.setattr(local, "engine", lambda: lambda image: (items, None))
    result, lines = local.scan(None)
    assert lines == ["SUBTOTAL 8,00", "TOTAL -19,90 EUR"]
    assert result.amount == Decimal("-19.90")


def test_no_text(monkeypatch):
    monkeypatch.setattr(local, "engine", lambda: lambda image: (None, None))
    result, lines = local.scan(None)
    assert not lines and result.issue == "missing_total"


def test_subtotal_has_no_total(monkeypatch):
    items = [box(0, 10, "SUBTOTAL"), box(90, 11, "8,00 EUR")]
    monkeypatch.setattr(local, "engine", lambda: lambda image: (items, None))
    result, _ = local.scan(None)
    assert result.amount is None
