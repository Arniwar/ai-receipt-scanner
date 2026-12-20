from decimal import Decimal

import pytest

from receipt_scanner import extract_total


def field(label, value, currency="EUR"):
    return {
        "Type": {"Text": "TOTAL"},
        "LabelDetection": {"Text": label},
        "ValueDetection": {"Text": value},
        "Currency": {"Code": currency},
    }


def expense(*fields):
    return extract_total({"ExpenseDocuments": [{"SummaryFields": list(fields)}]})


@pytest.mark.parametrize(
    "label", ["SUBTOTAL", "Sub total:", "Sub-total", "Importe subtotal", "Sub‑Total"]
)
@pytest.mark.parametrize("currency", ["EUR", "OTHER"])
def test_misclassified_subtotal(label, currency):
    result = expense(field(label, "8,00", currency))
    assert result.amount is None and result.issue == "subtotal_only"
    assert result.candidates[0].text.startswith(label)


def test_explicit_total_still_wins():
    result = expense(field("SUBTOTAL", "8,00"), field("TOTAL", "9,68"))
    assert result.amount == Decimal("9.68") and result.issue is None
