"""Five fictional test documents. Run this file to typeset the PNGs locally."""

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from receipt_scanner import extract_total


@dataclass(frozen=True)
class Receipt:
    name: str
    merchant: str
    rows: tuple[tuple[str, str], ...]
    expected: Decimal | None  # None means no explicit total on the document.


CASES = (
    Receipt(
        "01_cafe",
        "CAFE MIRADOR",
        (
            ("2 Cafes", "4,00"),
            ("2 Bocadillos", "8,50"),
            ("TOTAL", "12,50 EUR"),
            ("Efectivo", "20,00"),
            ("Cambio", "7,50"),
        ),
        Decimal("12.50"),
    ),
    Receipt(
        "02_mercat",
        "MERCAT DEL PI",
        (
            ("Fruita", "6,00"),
            ("Formatge", "9,00"),
            ("Pa", "2,00"),
            ("Subtotal", "17,00"),
            ("Descompte", "-2,00"),
            ("IMPORT TOTAL", "15,00 EUR"),
        ),
        Decimal("15.00"),
    ),
    Receipt(
        "03_tecnologia",
        "PIXEL NORTE",
        (
            ("Ordenador", "980,00"),
            ("Teclado", "40,30"),
            ("Subtotal", "1.020,30"),
            ("IVA 21%", "214,26"),
            ("TOTAL A PAGAR", "1.234,56 EUR"),
        ),
        Decimal("1234.56"),
    ),
    Receipt(
        "04_devolucion",
        "TALLER LUNA",
        (
            ("Devolucion", ""),
            ("Funda", "-19,90"),
            ("IMPORTE TOTAL", "-19,90 EUR"),
        ),
        Decimal("-19.90"),
    ),
    Receipt(
        "05_incompleto",
        "PAPEL Y TINTA",
        (
            ("Cuaderno", "5,00"),
            ("Rotuladores", "3,00"),
            ("SUBTOTAL", "8,00"),
            ("IVA 21%", "1,68"),
        ),
        None,
    ),
)


def simulate(case):
    """Supply clean transcribed lines. No OCR, SDK, image or network required."""
    return extract_total(
        {
            "Blocks": [
                {"BlockType": "LINE", "Text": f"{label} {value}".strip()}
                for label, value in case.rows
            ]
        }
    )


def verdict(case, amount, currency, issue):
    if issue or amount is None or not currency:
        return "review"
    if case.expected == amount and currency == "EUR":
        return "exact"
    return "wrong"


def render(case):
    from PIL import Image, ImageDraw, ImageFont

    def font(size, bold=False):
        for family in (
            ("consolab.ttf", "DejaVuSansMono-Bold.ttf")
            if bold
            else ("consola.ttf", "DejaVuSansMono.ttf")
        ):
            try:
                return ImageFont.truetype(family, size)
            except OSError:
                continue
        return ImageFont.load_default(size=size)

    image = Image.new("RGB", (850, 410 + 70 * len(case.rows)), "white")
    draw = ImageDraw.Draw(image)
    ink = "#161f28"

    def put(x, y, text, face, anchor="lm"):
        draw.text((x, y), text, fill=ink, font=face, anchor=anchor)

    put(425, 76, case.merchant, font(52, True), "mm")
    put(425, 142, "MUESTRA FICTICIA  /  " + case.name[:2], font(28), "mm")
    put(60, 211, "15/12/2026", font(30))
    put(790, 211, "EUR", font(30), "rm")
    draw.line((60, 250, 790, 250), fill=ink, width=3)
    for i, (label, value) in enumerate(case.rows):
        y = 302 + i * 70
        strong = label in {"TOTAL", "IMPORT TOTAL", "TOTAL A PAGAR", "IMPORTE TOTAL"}
        face = font(41 if strong else 37, strong)
        if strong:
            draw.line((60, y - 35, 790, y - 35), fill=ink, width=2)
        put(60, y, label, face)
        put(790, y, value, face, "rm")
    draw.line((60, image.height - 110, 790, image.height - 110), fill=ink, width=3)
    put(425, image.height - 60, "SIN VALIDEZ FISCAL", font(26), "mm")
    return image


if __name__ == "__main__":
    folder = Path(__file__).parent / "examples" / "synthetic"
    folder.mkdir(parents=True, exist_ok=True)
    for case in CASES:
        path = folder / (case.name + ".png")
        render(case).save(path)
        print(path.name)
