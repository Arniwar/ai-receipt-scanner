from decimal import Decimal

import pytest

from receipt_scanner import extract_total, parse_amount


def lines(*texts):
    return {"Blocks": [{"BlockType": "LINE", "Text": text} for text in texts]}


def pair(key, value, prefix="a"):
    return [
        {
            "BlockType": "KEY_VALUE_SET",
            "Id": prefix,
            "EntityTypes": ["KEY"],
            "Relationships": [
                {"Type": "CHILD", "Ids": [prefix + "k"]},
                {"Type": "VALUE", "Ids": [prefix + "v"]},
            ],
        },
        {
            "BlockType": "KEY_VALUE_SET",
            "Id": prefix + "v",
            "EntityTypes": ["VALUE"],
            "Relationships": [{"Type": "CHILD", "Ids": [prefix + "w"]}],
        },
        {"BlockType": "WORD", "Id": prefix + "k", "Text": key},
        {"BlockType": "WORD", "Id": prefix + "w", "Text": value},
    ]


@pytest.mark.parametrize(
    "text,expected",
    [
        ("TOTAL 12,50 EUR", "12.50"),
        ("TOTAL 1.234,56 EUR", "1234.56"),
        ("TOTAL A PAGAR: 1,234.56 €", "1234.56"),
        ("IMPORT TOTAL 10.00 EUR", "10.00"),
        ("TOTAL -12,50 €", "-12.50"),
        ("TOTAL 15 EUR", "15.00"),
        ("Total 12,50 € IVA incl. 2,17", "12.50"),
        ("TOTAL 0,00 EUR", "0.00"),
    ],
)
def test_explicit_total(text, expected):
    result = extract_total(lines(text))
    assert (result.amount, result.currency) == (Decimal(expected), "EUR")
    assert result.issue is None
    assert result.candidates[0].text == text


@pytest.mark.parametrize(
    "texts",
    [
        ("SUBTOTAL 8,00", "IVA 2,00"),
        ("Articulo 12,00", "Efectivo 20,00"),
        ("CAMBIO 3,00", "DESCUENTO 4,00"),
        ("TOTAL IVA 2,00 EUR",),
        ("TOTAL 10,00 EUR", "TOTAL 11,00 EUR"),
        ("TOTAL 1.234 EUR",),
        ("TOTAL 10,00 15,00 EUR",),
        ("TOTAL 12,3456 EUR",),
        ("ilegible",),
        (),
    ],
)
def test_no_reliable_amount(texts):
    result = extract_total(lines(*texts))
    assert result.amount is None and result.issue


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("1 234,56", "1234.56"),
        ("(12,50)", "-12.50"),
        ("−3.50", "-3.50"),
        ("1.234.567,89", "1234567.89"),
        ("1,234,567.89", "1234567.89"),
    ],
)
def test_decimal(raw, expected):
    assert parse_amount(raw) == Decimal(expected)


@pytest.mark.parametrize("raw", ["1,234", "1.234", "1.23.45", "12,3,4", "1O.99", ""])
def test_invalid_amount(raw):
    assert parse_amount(raw) is None


def test_tax_and_discount_do_not_override_total():
    result = extract_total(
        lines(
            "IVA 10% 1,00",
            "IVA 21% 2,10",
            "TOTAL 20,00 EUR",
            "DESCUENTO 3,10",
            "EFECTIVO 50,00",
        )
    )
    assert result.amount == Decimal("20.00")


def test_unknown_currency_is_not_eur():
    result = extract_total(lines("TOTAL 12,50"))
    assert result.amount == Decimal("12.50")
    assert result.currency is None and result.issue


def test_forms_not_prioritized_over_explicit_line():
    doc = lines("TOTAL 10,00 USD")
    doc["Blocks"].extend(pair("SUBTOTAL", "8,00 USD"))
    assert extract_total(doc).currency == "USD"
    assert extract_total(doc).amount == Decimal(10)


def test_repeated_keys_and_unordered_blocks():
    blocks = pair("TOTAL", "12,00 €") + pair("TOTAL", "15,00 €", "b")
    result = extract_total({"Blocks": blocks[::-1]})
    assert result.amount is None and len(result.candidates) == 2


def test_agreeing_sources_keep_evidence():
    doc = lines("TOTAL 1.234,56")
    doc["Blocks"].extend(pair("TOTAL", "1.234,56 EUR")[::-1])
    result = extract_total(doc)
    assert result.issue is None and result.amount == Decimal("1234.56")
    assert {c.source for c in result.candidates} == {"LINE", "FORMS"}


def test_currencies_conflict():
    assert extract_total(lines("TOTAL 10 EUR", "TOTAL 10 USD")).amount is None


@pytest.mark.parametrize(
    "blocks",
    [pair("TOTAL", "8")[:-1], pair("TOTAL", "")[::2], pair("TOTAL", ""), [{}], []],
)
def test_missing_references(blocks):
    assert extract_total({"Blocks": blocks}).issue


@pytest.mark.parametrize(
    "text", ["TOTAL 1 EUR 234", "TOTAL $12 EUR", "TOTAL 10 EUR USD"]
)
def test_invalid_currency_position_or_mismatch(text):
    assert extract_total(lines(text)).amount is None


def test_dollar_sign_alone_is_ambiguous():
    result = extract_total(lines("TOTAL $12.50"))
    assert result.amount == Decimal("12.50") and result.issue == "unknown_currency"


def test_words_in_child_order_and_multiple_values():
    blocks = pair("TOTAL", "12,50")
    blocks.append({"BlockType": "WORD", "Id": "unit", "Text": "EUR"})
    blocks[1]["Relationships"][0]["Ids"].append("unit")
    assert extract_total({"Blocks": blocks[::-1]}).currency == "EUR"
    blocks[0]["Relationships"][1]["Ids"].append("bv")
    blocks.extend(pair("TOTAL", "13 EUR", "b")[1:])
    assert extract_total({"Blocks": blocks}).issue == "conflicting_totals"


def test_expense_summary():
    doc = {
        "ExpenseDocuments": [
            {
                "SummaryFields": [
                    {"Type": {"Text": "SUBTOTAL"}, "ValueDetection": {"Text": "5,00"}},
                    {
                        "Type": {"Text": "TOTAL"},
                        "ValueDetection": {"Text": "6,05", "Confidence": 97.1},
                        "Currency": {"Code": "EUR"},
                    },
                ]
            }
        ]
    }
    result = extract_total(doc)
    assert result.amount == Decimal("6.05") and result.currency == "EUR"
    assert result.candidates[0].confidence == 97.1
    doc["ExpenseDocuments"] *= 2
    assert extract_total(doc).amount is None
