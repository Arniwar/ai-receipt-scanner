from decimal import Decimal
from io import BytesIO

import pytest

from receipt_scanner.textract import validate_image
from samples import CASES, render, simulate, verdict


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.name)
def test_transcription(case):
    result = simulate(case)
    assert result.amount == case.expected
    if case.expected is None:
        assert result.issue == "missing_total"
    else:
        assert result.currency == "EUR" and result.issue is None


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.name)
def test_rendered_input(case):
    pytest.importorskip("PIL")
    buffer = BytesIO()
    render(case).save(buffer, format="PNG")
    validate_image(buffer.getvalue())


def test_scoring():
    cafe, *_, incomplete = CASES
    assert verdict(cafe, Decimal("12.50"), "EUR", None) == "exact"
    assert verdict(cafe, Decimal("12.51"), "EUR", None) == "wrong"
    assert verdict(cafe, Decimal("12.50"), "USD", None) == "wrong"
    assert verdict(cafe, Decimal("12.50"), None, "unknown_currency") == "review"
    assert verdict(incomplete, None, None, "missing_total") == "review"
    assert verdict(incomplete, Decimal("9.68"), "EUR", None) == "wrong"
