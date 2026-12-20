"""Single-session receipt review using local OCR. No AWS calls."""

import base64
import csv
import hashlib
import io
import os
from decimal import Decimal
from html import escape
from pathlib import Path

from receipt_scanner import parse_amount
from receipt_scanner.local import scan
from samples import CASES, render

os.environ["GRADIO_ANALYTICS_ENABLED"] = "False"
TICKETS = {case.name: case for case in CASES}


def money(amount):
    return f"{amount:.2f}".replace(".", ",")


def csv_bytes(records):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, delimiter=";")
    writer.writerow(["Establecimiento", "Importe", "Moneda"])
    for merchant, amount in records.values():
        # Keep spreadsheet applications from interpreting user text as formulas.
        if merchant.lstrip().startswith(("=", "+", "-", "@")):
            merchant = "'" + merchant
        writer.writerow([merchant, money(amount), "EUR"])
    return stream.getvalue().encode("utf-8-sig")


def ledger(records):
    total = sum((amount for _, amount in records.values()), Decimal(0))
    rows = "".join(
        f"<tr><td>{escape(name)}</td><td>{money(value)} €</td></tr>"
        for name, value in records.values()
    )
    if records:
        data = base64.b64encode(csv_bytes(records)).decode("ascii")
        export = f'<a download="gastos.csv" href="data:text/csv;base64,{data}">Descargar CSV ↓</a>'
    else:
        export = ""
        rows = '<tr><td colspan="2">Aquí aparecerán los gastos que confirmes.</td></tr>'
    return f"""<section class="ledger"><div><h2>Gastos de la sesión</h2>{export}
    <strong>{money(total)} €</strong></div><table><tbody>{rows}</tbody></table></section>"""


def review(image, records, merchant=""):
    image = image.convert("RGB")
    key = hashlib.sha256(str(image.size).encode() + image.tobytes()).hexdigest()
    result, lines = scan(image)
    amount = ""
    note = "Revisa los datos antes de confirmar."
    if result.currency not in (None, "EUR") or any(
        c.currency not in (None, "EUR") for c in result.candidates
    ):
        key = None
        note = "Este registro solo admite euros. No se realizará ninguna conversión."
    elif key in records:
        merchant, value = records[key]
        amount = money(value)
        note = "Ya registrado. Confirmar actualizará el mismo gasto."
    elif result.issue:
        note = {
            "unknown_currency": "Comprueba que el importe esté en euros antes de introducirlo.",
            "conflicting_totals": "Se detectaron varios totales. Comprueba el ticket.",
            "invalid_amount": "El importe es ambiguo. Comprueba el ticket.",
        }.get(result.issue, "Falta un total explícito. No se ha usado el subtotal.")
    else:
        amount = money(result.amount)
    evidence = " · ".join(c.text for c in result.candidates) or "Sin total identificado"
    return image, merchant, amount, evidence, note, key, "\n".join(lines)


def example(key, records):
    case = TICKETS[key]
    return review(render(case), records, case.merchant.title())


def upload(data, records):
    from PIL import Image, ImageOps

    from receipt_scanner.textract import ScanError, validate_image

    try:
        validate_image(data)
        with Image.open(io.BytesIO(data)) as image:
            return review(ImageOps.exif_transpose(image), records)
    except (ScanError, ValueError, RuntimeError, OSError):
        return (
            None,
            "",
            "",
            "",
            "No se pudo leer el ticket. Usa un PNG o JPEG de hasta 5 MB y 16 MP.",
            None,
            "",
        )


def confirm(key, merchant, raw, records):
    merchant = " ".join(merchant.split())
    amount = parse_amount(raw)
    if not key:
        message = "Selecciona un ticket válido en euros."
    elif not merchant or len(merchant) > 100:
        message = "Escribe un establecimiento de hasta 100 caracteres."
    elif amount is None or abs(amount) >= Decimal(1000000000):
        message = "Introduce un importe en euros, por ejemplo 12,50."
    else:
        message = "Gasto actualizado." if key in records else "Gasto confirmado."
        records = {**records, key: (merchant, amount)}
    return records, ledger(records), message


def build():
    import gradio as gr

    first = CASES[0].name
    initial = example(first, {})
    with gr.Blocks(title="AI Receipt Scanner", analytics_enabled=False) as demo:
        records = gr.State({})
        key = gr.State(initial[5])
        gr.HTML("""<header class="mast"><div><h1>AI Receipt Scanner</h1>
        <p>Lee un ticket, revisa el importe y guarda el gasto.</p></div>
        <span>● &nbsp; RapidOCR local</span></header>""")
        with gr.Row():
            with gr.Column(elem_classes="panel"):
                gr.Markdown("### 1 · Ticket")
                with gr.Row():
                    selected = gr.Dropdown(
                        [(case.merchant.title(), case.name) for case in CASES],
                        value=first,
                        label="Ejemplos",
                        show_label=False,
                        filterable=False,
                        scale=2,
                        min_width=155,
                    )
                    picker = gr.UploadButton(
                        "Subir imagen",
                        type="binary",
                        file_types=[".png", ".jpg", ".jpeg"],
                        min_width=120,
                    )
                image = gr.Image(
                    value=initial[0],
                    format="png",
                    interactive=False,
                    show_label=False,
                    height=355,
                    buttons=["fullscreen"],
                )
            with gr.Column(elem_classes="panel"):
                gr.Markdown("### 2 · Revisión")
                merchant = gr.Textbox(
                    value=initial[1],
                    label="Establecimiento",
                    placeholder="Nombre del comercio",
                    max_lines=1,
                )
                amount = gr.Textbox(
                    value=initial[2],
                    label="Importe en euros",
                    placeholder="0,00",
                    max_lines=1,
                    elem_id="amount",
                )
                evidence = gr.Textbox(
                    value=initial[3], label="Lectura del total", interactive=False
                )
                with gr.Accordion("Ver texto reconocido", open=False):
                    transcript = gr.Textbox(
                        value=initial[6], interactive=False, show_label=False, lines=6
                    )
                note = gr.Markdown(initial[4])
                save = gr.Button("Confirmar gasto", variant="primary")
        table = gr.HTML(ledger({}))
        with gr.Row():
            gr.Markdown("Solo se exportan los gastos confirmados en esta sesión.")
            reset = gr.Button("Vaciar registro", size="sm", scale=0)
        outputs = [image, merchant, amount, evidence, note, key, transcript]
        selected.input(example, [selected, records], outputs)
        picker.upload(
            lambda data, r: (*upload(data, r), None),
            [picker, records],
            [*outputs, selected],
            api_name="read_upload",
        )
        save.click(confirm, [key, merchant, amount, records], [records, table, note])
        reset.click(
            lambda: ({}, ledger({}), "Registro vacío."), outputs=[records, table, note]
        )
    return demo


if __name__ == "__main__":
    import gradio as gr

    build().launch(
        server_name="127.0.0.1",
        share=False,
        theme=gr.themes.Soft(primary_hue="teal", font=["system-ui", "sans-serif"]),
        css=Path(__file__).with_name("style.css").read_text(encoding="utf-8"),
        footer_links=[],
    )
