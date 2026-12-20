import sys
from io import BytesIO
from unittest.mock import Mock

import pytest

pytest.importorskip("boto3")
pytest.importorskip("PIL")
import boto3
from botocore.exceptions import EndpointConnectionError, NoCredentialsError
from botocore.stub import Stubber
from PIL import Image

from receipt_scanner import textract


@pytest.fixture
def image():
    buffer = BytesIO()
    Image.new("RGB", (50, 50), "white").save(buffer, format="PNG")
    return buffer.getvalue()


@pytest.fixture
def stub(monkeypatch):
    # No account, external endpoint, real credential chain or HTTP traffic.
    monkeypatch.setenv("AWS_CONFIG_FILE", "nonexistent-test-config")
    monkeypatch.setenv("AWS_SHARED_CREDENTIALS_FILE", "nonexistent-test-credentials")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_EC2_METADATA_DISABLED", "true")
    monkeypatch.delenv("AWS_PROFILE", raising=False)
    monkeypatch.delenv("AWS_DEFAULT_PROFILE", raising=False)
    monkeypatch.setenv("AWS_ENDPOINT_URL_TEXTRACT", "http://127.0.0.1:1")
    client = textract.create_client("eu-west-1")
    assert client.meta.config.retries["total_max_attempts"] == 1
    with Stubber(client) as fake:
        yield client, fake
        fake.assert_no_pending_responses()


def test_forms(stub, image):
    client, fake = stub
    fake.add_response(
        "analyze_document",
        {"Blocks": [{"BlockType": "LINE", "Text": "TOTAL 12,50 EUR"}]},
        {"Document": {"Bytes": image}, "FeatureTypes": ["FORMS"]},
    )
    result = textract.analyze(image, "forms", client=client)
    assert str(result.amount) == "12.50" and result.currency == "EUR"


def test_expense(stub, image):
    client, fake = stub
    fake.add_response(
        "analyze_expense",
        {
            "ExpenseDocuments": [
                {
                    "SummaryFields": [
                        {
                            "Type": {"Text": "TOTAL"},
                            "ValueDetection": {"Text": "11.25"},
                            "Currency": {"Code": "USD"},
                        }
                    ]
                }
            ]
        },
        {"Document": {"Bytes": image}},
    )
    result = textract.analyze(image, "expense", client=client)
    assert str(result.amount) == "11.25" and result.currency == "USD"


@pytest.mark.parametrize(
    "code",
    [
        "ExpiredTokenException",
        "AccessDeniedException",
        "BadDocumentException",
        "ThrottlingException",
    ],
)
def test_service_error(stub, image, code):
    client, fake = stub
    fake.add_client_error("analyze_expense", service_error_code=code)
    with pytest.raises(textract.ScanError, match=code):
        textract.analyze(image, "expense", client=client)


@pytest.mark.parametrize(
    "error", [NoCredentialsError(), EndpointConnectionError(endpoint_url="test")]
)
def test_local_failure(image, error):
    client = Mock()
    client.analyze_expense.side_effect = error
    with pytest.raises(textract.ScanError, match=type(error).__name__):
        textract.analyze(image, "expense", client=client)
    client.analyze_expense.assert_called_once()


@pytest.mark.parametrize("data", [b"", b"invalid", b"x" * (textract.MAX_BYTES + 1)])
def test_bad_input_never_sent(data):
    client = Mock()
    with pytest.raises(textract.ScanError):
        textract.analyze(data, "forms", client=client)
    client.analyze_document.assert_not_called()


def test_cli_default_is_local(tmp_path, monkeypatch, image, capsys):
    path = tmp_path / "test.png"
    path.write_bytes(image)
    monkeypatch.setattr(boto3, "Session", Mock(side_effect=AssertionError))
    monkeypatch.setattr(sys, "argv", ["scan", str(path), "--mode", "forms"])
    textract.main()
    assert "Nothing sent" in capsys.readouterr().out
