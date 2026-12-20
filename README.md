# AI Receipt Scanner

Read Spanish and Catalan receipts on your computer, check the detected total and export confirmed expenses to CSV. The Gradio app uses RapidOCR on CPU and requires no AWS account.

This project grew out of my M3 EAC5 assignment in AI and Big Data. I extended the original Textract notebook with local OCR, explicit review of ambiguous amounts, duplicate handling and automated tests.

[Explore the experiment in Spanish](experimento.ipynb) · [See the five sample receipts](examples/synthetic)

## Local Gradio demo

From this directory with Python 3.11, create the virtual environment once if necessary.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-ui.txt
.\.venv\Scripts\python.exe app.py
```

Open the printed localhost URL. RapidOCR reads the five examples and uploaded PNG/JPEG images locally (up to 5 MB and 16 MP). Example merchant names are supplied. For uploads, enter the merchant yourself. Verify the total and confirm. Confirming identical image pixels again updates the existing entry. A new photo of the same receipt may count separately.

![Receipt review in the local Gradio demo](docs/screenshots/gradio.png)

**Descargar CSV** appears after confirmation. The download contains merchant, signed amount and currency for the current session only. It uses UTF-8 with BOM, semicolons and decimal commas. Formula-like merchant names receive a leading apostrophe. Only EUR is supported. Download before refreshing or clearing the session. Gradio may cache uploads on disk, so prefer fictional receipts.

## Comparing local OCR and AWS Textract

The final section of [experimento.ipynb](experimento.ipynb) uses the same local engine on five PNGs. The original five PNGs are included. In Jupyter or VS Code, select the demo environment as the Python kernel (install ipykernel if needed) and run the cells in order from the repository root. The AWS observations are stored offline.

| Method | Exact amount and currency | Incomplete receipt | Mean time per image |
|---|---:|---|---:|
| Textract FORMS | 4/4 | No total | 1.934 s |
| Textract Expense | 4/4 | Subtotal flagged for review | 1.616 s |
| RapidOCR on CPU | 4/4 | No total | 1.115 s |

Local model startup took another 1.27 s. These are single runs on one synthetic layout. Network time is included for AWS. This comparison measures total extraction, not character accuracy.

## Tests and extraction rules

To run the tests, use the environment from the demo. The extractor itself uses only the Python standard library.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

The optional SDK tests are skipped until the AWS dependencies are installed. All tests use synthetic data.

```python
from receipt_scanner import extract_total

result = extract_total({"Blocks": [{"BlockType": "LINE", "Text": "TOTAL 1.234,56 EUR"}]})
print(result.amount, result.currency, result.issue)  # 1234.56 EUR None
```

The extractor recognizes explicit Spanish and Catalan labels. It accepts integers and two decimal places. A single separator followed by three digits needs review. Missing, invalid or conflicting totals produce no amount. Missing currency keeps the amount for review. A clear result is still a proposal. Confidence, if present, comes from the source field or line. The code does not infer a total from prices, taxes or cash paid.

## Optional Amazon Textract experiment

The notebook compares local OCR with ten recorded calls from AWS Academy. In the incomplete receipt, AnalyzeExpense classified SUBTOTAL as TOTAL. Missing currency triggered a review. The extractor now checks the printed label too. [Regression tests](tests/test_subtotal.py) cover this case with and without EUR.

To install the AWS adapter, run all tests and validate a sample locally without sending it to AWS, use these commands.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-aws.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m receipt_scanner.textract examples/synthetic/01_cafe.png --mode forms
```

For a live experiment, check account permissions, region and [Textract pricing](https://aws.amazon.com/textract/pricing/). Configure temporary credentials outside the repository. Add both `--send-to-aws` and `--region` with the chosen region to send one image. Charges may apply. An optional `--profile` selects a named AWS profile. SDK retries are disabled.

- `--mode forms` uses AnalyzeDocument with FORMS and compares key/value pairs and lines.
- `--mode expense` uses AnalyzeExpense and selects TOTAL from SummaryFields for one receipt.

Use fictional images only. Keep credentials and full API responses out of the notebook.
