"""Find a proposed total for one receipt. Never register a payment here."""

import re
from dataclasses import dataclass
from decimal import Decimal

from .amounts import parse_amount


@dataclass(frozen=True)
class Candidate:
    source: str
    text: str
    amount: Decimal | None
    currency: str | None
    confidence: float | None = None
    label: str = ""


@dataclass(frozen=True)
class Result:
    amount: Decimal | None
    currency: str | None
    issue: str | None
    candidates: tuple[Candidate, ...] = ()


LABEL = re.compile(
    r"^(?:importe?\s+total|total\s+a\s+pagar|a\s+pagar|total)\b", re.IGNORECASE
)
CURRENCY = re.compile(
    r"€|(?<![A-Z])(?:EUR|USD|GBP|CHF|CAD|MXN|AUD)(?![A-Z])|£", re.IGNORECASE
)
SYMBOLS = {"€": "EUR", "£": "GBP"}
SUBTOTAL = re.compile(r"\bsub[\s\-_‐‑–—]*total\b", re.IGNORECASE)


def candidate(source, text, value, confidence=None, code=None, label=""):
    value = re.split(r"\s+IVA\b", value, maxsplit=1, flags=re.IGNORECASE)[0].strip()
    codes = {SYMBOLS.get(c, c.upper()) for c in CURRENCY.findall(value)}
    if code and code != "OTHER":
        codes.add(code.upper())
    # Strip currency only at the edges. "1 EUR 234" is not one amount.
    number = value
    for token in CURRENCY.finditer(value):
        if token.start() == 0:
            number = number.removeprefix(token.group())
        elif token.end() == len(value):
            number = number.removesuffix(token.group())
    if codes <= {"USD", "CAD", "AUD", "MXN"}:
        number = number.strip().removeprefix("$")
    amount = parse_amount(number) if len(codes) <= 1 else None
    return Candidate(
        source,
        text,
        amount,
        next(iter(codes)) if len(codes) == 1 else None,
        confidence,
        label,
    )


def related(block, kind):
    for relation in block.get("Relationships", []):
        if relation.get("Type") == kind:
            yield from relation.get("Ids", [])


def words(block, index):
    parts = []
    for child in related(block, "CHILD"):
        word = index.get(child, {})
        if word.get("BlockType") == "WORD" and word.get("Text"):
            parts.append(word["Text"])
        elif word.get("BlockType") != "SELECTION_ELEMENT":
            return ""  # Never concatenate a partial amount after a missing word.
    return " ".join(parts).strip()


def block_candidates(blocks):
    index = {b["Id"]: b for b in blocks if b.get("Id")}
    for block in blocks:
        if block.get("BlockType") == "LINE":
            text = block.get("Text", "").strip()
            label = LABEL.match(text)
            if label:
                value = text[label.end() :].lstrip(" :=")
                if value and not re.match(
                    r"^(?:IVA|impuestos|descuento|ahorro)\b", value, re.IGNORECASE
                ):
                    yield candidate("LINE", text, value, block.get("Confidence"))
        elif block.get("BlockType") == "KEY_VALUE_SET" and "KEY" in block.get(
            "EntityTypes", []
        ):
            key = words(block, index).rstrip(" :=")
            if LABEL.fullmatch(key):
                for ref in related(block, "VALUE"):
                    field = index.get(ref, {})
                    if "VALUE" in field.get("EntityTypes", []):
                        value = words(field, index)
                        if value:
                            yield candidate(
                                "FORMS",
                                f"{key}: {value}",
                                value,
                                field.get("Confidence"),
                            )


def expense_candidates(document):
    for field in document.get("SummaryFields", []):
        if field.get("Type", {}).get("Text") == "TOTAL":
            detection = field.get("ValueDetection", {})
            label = field.get("LabelDetection", {}).get("Text", "TOTAL")
            value = detection.get("Text", "")
            yield candidate(
                "EXPENSE",
                f"{label}: {value}",
                value,
                detection.get("Confidence"),
                field.get("Currency", {}).get("Code"),
                label=label,
            )


def extract_total(response: dict) -> Result:
    """Accept AnalyzeDocument blocks or the summary of a single AnalyzeExpense receipt."""
    if "ExpenseDocuments" in response:
        docs = response["ExpenseDocuments"]
        if len(docs) != 1:
            return Result(None, None, "multiple_receipts" if docs else "missing_total")
        # AnalyzeExpense sometimes assigns type TOTAL to a printed SUBTOTAL.
        fields = tuple(expense_candidates(docs[0]))
        candidates = tuple(c for c in fields if not SUBTOTAL.search(c.label))
        if fields and not candidates:
            return Result(None, None, "subtotal_only", fields)
    else:
        candidates = tuple(block_candidates(response.get("Blocks", [])))

    if not candidates:
        return Result(None, None, "missing_total")
    amounts = {c.amount for c in candidates}
    currencies = {c.currency for c in candidates if c.currency}
    if None in amounts:
        return Result(None, None, "invalid_amount", candidates)
    if len(amounts) > 1 or len(currencies) > 1:
        return Result(None, None, "conflicting_totals", candidates)
    currency = next(iter(currencies), None)
    return Result(
        candidates[0].amount,
        currency,
        None if currency else "unknown_currency",
        candidates,
    )
