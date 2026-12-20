"""Strict parsing of a single monetary value, without guessing the locale."""

import re
from decimal import Decimal


def parse_amount(raw: str) -> Decimal | None:
    text = " ".join(raw.split()).replace("−", "-")
    negative = text.startswith("(") and text.endswith(")")
    if negative:
        text = text[1:-1].strip()
    elif text.startswith("-"):
        negative = True
        text = text[1:].strip()

    for decimal, grouping in [(",", r"\."), (r"\.", ",")]:
        integer = rf"(?:\d+|\d{{1,3}}(?:{grouping}\d{{3}})+|\d{{1,3}}(?: \d{{3}})+)"
        match = re.fullmatch(rf"({integer})(?:{decimal}(\d{{2}}))?", text)
        if match:
            whole, fraction = match.groups()
            # A single separator followed by three digits can indicate precision or thousands.
            if not fraction and whole.count(".") + whole.count(",") == 1:
                return None
            digits = re.sub(r"[., ]", "", whole)
            return Decimal(
                ("-" if negative else "") + digits + "." + (fraction or "00")
            )
    return None
