import csv
from decimal import Decimal

from app import confirm, csv_bytes, ledger


def test_double_click_and_edit():
    records = confirm("a", "Cafe", "12,50", {})[0]
    assert confirm("a", "Cafe", "12,50", records)[0] == records
    updated, html, _ = confirm("a", "Cafe", "11,25", records)
    assert len(updated) == 1 and "11,25" in html
    assert records["a"][1] == Decimal("12.50")
    assert updated["a"][1] == Decimal("11.25")


def test_csv_matches_refund_and_total():
    records = confirm("a", "Café; Plaza", "12,50", {})[0]
    records, html, _ = confirm("b", "Luna", "-19,90", records)
    assert "-7,40" in html
    rows = list(
        csv.reader(csv_bytes(records).decode("utf-8-sig").splitlines(), delimiter=";")
    )
    assert rows == [
        ["Establecimiento", "Importe", "Moneda"],
        ["Café; Plaza", "12,50", "EUR"],
        ["Luna", "-19,90", "EUR"],
    ]


def test_empty_and_invalid_entries():
    assert not confirm("a", "Cafe", "", {})[0]
    assert not confirm(None, "Cafe", "12,50", {})[0]
    assert not confirm("a", " ", "12,50", {})[0]
    assert "download=" not in ledger({})


def test_merchant_is_plain_text():
    records, html, _ = confirm("a", "=1+1<script>", "1,50", {})
    assert "<script>" not in html
    assert "'=1+1" in csv_bytes(records).decode("utf-8-sig")
