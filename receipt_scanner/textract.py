"""Optional, single-image Textract experiment for AWS Academy."""

import argparse
from io import BytesIO
from pathlib import Path

from .extraction import Result, extract_total

MAX_BYTES = 5_000_000  # Local limits for the exercise, independent of AWS quotas.
MAX_PIXELS = 16_000_000


class ScanError(Exception):
    """Short error safe to display without SDK request details."""


def validate_image(data: bytes):
    from PIL import Image

    if not data or len(data) > MAX_BYTES:
        raise ScanError("Image must be nonempty and at most 5 MB.")
    try:
        with Image.open(BytesIO(data), formats=["PNG", "JPEG"]) as image:
            if image.width * image.height > MAX_PIXELS or image.n_frames != 1:
                raise ScanError("Expected one image of at most 16 megapixels.")
            image.verify()
        with Image.open(BytesIO(data)) as image:
            image.load()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise ScanError("Invalid JPEG or PNG image.") from None


def create_client(region: str, profile: str | None = None):
    import boto3
    from botocore.config import Config

    session = boto3.Session(region_name=region, profile_name=profile)
    return session.client(
        "textract",
        config=Config(
            retries={"total_max_attempts": 1}, connect_timeout=5, read_timeout=30
        ),
    )


def analyze(data: bytes, mode: str, *, client) -> Result:
    """The caller supplies either a stubbed client or an explicitly enabled real client."""
    from botocore.exceptions import BotoCoreError, ClientError

    validate_image(data)
    try:
        if mode == "forms":
            response = client.analyze_document(
                Document={"Bytes": data}, FeatureTypes=["FORMS"]
            )
        elif mode == "expense":
            response = client.analyze_expense(Document={"Bytes": data})
        else:
            raise ValueError("Expected forms or expense")
    except ClientError as error:
        code = error.response["Error"]["Code"]
        raise ScanError(f"Textract rejected the request ({code}).") from None
    except BotoCoreError as error:
        raise ScanError(
            f"AWS session or connection failed ({type(error).__name__})."
        ) from None
    return extract_total(response)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--mode", choices=["forms", "expense"], required=True)
    parser.add_argument("--region")
    parser.add_argument("--profile")
    parser.add_argument(
        "--send-to-aws",
        action="store_true",
        help="Send the image to Textract once. May incur charges.",
    )
    args = parser.parse_args()
    try:
        with args.image.open("rb") as file:
            data = file.read(MAX_BYTES + 1)
        validate_image(data)
    except (OSError, ScanError) as error:
        parser.error(str(error))
    if not args.send_to_aws:
        print("Image validated locally. No OCR performed. Nothing sent to AWS.")
        return
    if not args.region:
        parser.error("Specify --region before sending an image.")
    from botocore.exceptions import BotoCoreError

    try:
        client = create_client(args.region, args.profile)
        result = analyze(data, args.mode, client=client)
    except ScanError as error:
        parser.error(str(error))
    except BotoCoreError as error:
        parser.error(f"Cannot initialize AWS session ({type(error).__name__}).")
    print("Proposed total:", result.amount, result.currency or "unknown currency")
    print("Review:", result.issue or "confirm manually")


if __name__ == "__main__":
    main()
