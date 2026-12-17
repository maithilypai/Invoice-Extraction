import io
import os
import re
import shutil
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import pymupdf
import pytesseract
from PIL import Image, ImageOps, UnidentifiedImageError
from pytesseract import TesseractError, TesseractNotFoundError


MAX_PDF_PAGES = 100
MAX_IMAGE_PIXELS = 50_000_000
OCR_TIMEOUT_SECONDS = 45
MIN_NATIVE_TEXT_CHARACTERS = 40
TESSERACT_CMD = os.environ.get(
    "TESSERACT_CMD",
    r"C:\Program Files\Tesseract-OCR\tesseract.exe"
    if os.name == "nt"
    else shutil.which("tesseract") or "tesseract",
)
pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD

_NUMBER = r"[+-]?(?:\d{1,3}(?:[,.]\d{3})+|\d+)(?:[,.]\d+)?"
_MONEY_TOKEN = re.compile(
    rf"(?:[A-Z]{{3}}\s*)?(?:US\$|₹|Rs\.?|[$€£¥])?\s*\(?{_NUMBER}\)?",
    re.IGNORECASE,
)
_MONTH = (
    r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|"
    r"Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|"
    r"Nov(?:ember)?|Dec(?:ember)?)"
)
_DATE = (
    rf"(?:\d{{4}}[/-]\d{{1,2}}[/-]\d{{1,2}}"
    rf"|\d{{1,2}}[/-]\d{{1,2}}[/-]\d{{2,4}}"
    rf"|\d{{1,2}}\s+{_MONTH}\s+\d{{4}}"
    rf"|{_MONTH}\s+\d{{1,2}},?\s+\d{{4}})"
)


class ExtractionError(Exception):
    """Raised when a document cannot be read or OCR cannot complete."""


def _configured_tesseract() -> str:
    command = TESSERACT_CMD.strip()
    if not command:
        raise ExtractionError("Tesseract OCR is not configured.")
    if Path(command).is_absolute():
        if not Path(command).is_file():
            raise ExtractionError("Tesseract OCR is not available at the configured location.")
    elif shutil.which(command) is None:
        raise ExtractionError("Tesseract OCR is not installed or is not on PATH.")
    return command


def _ocr(image: Image.Image) -> str:
    pytesseract.pytesseract.tesseract_cmd = _configured_tesseract()
    try:
        return pytesseract.image_to_string(
            ImageOps.autocontrast(image.convert("L")),
            lang="eng",
            config="--psm 6",
            timeout=OCR_TIMEOUT_SECONDS,
        ).strip()
    except TesseractNotFoundError as exc:
        raise ExtractionError("Tesseract OCR could not be started.") from exc
    except (TesseractError, RuntimeError, OSError) as exc:
        raise ExtractionError("Tesseract OCR could not read this document.") from exc


def _read_pdf(file_path: str | Path) -> tuple[str, str]:
    try:
        with pymupdf.open(file_path) as pdf:
            if pdf.is_encrypted:
                raise ExtractionError("Password-protected PDF files are not supported.")
            if pdf.page_count == 0:
                raise ExtractionError("The PDF contains no pages.")
            if pdf.page_count > MAX_PDF_PAGES:
                raise ExtractionError(f"PDF files must contain no more than {MAX_PDF_PAGES} pages.")

            pages: list[str] = []
            used_ocr = False
            for page in pdf:
                text = page.get_text("text").strip()
                if len(text) < MIN_NATIVE_TEXT_CHARACTERS:
                    pixmap = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False)
                    with Image.open(io.BytesIO(pixmap.tobytes("png"))) as rendered:
                        text = _ocr(rendered)
                    used_ocr = True
                pages.append(text)
    except ExtractionError:
        raise
    except (OSError, ValueError, pymupdf.FileDataError, pymupdf.EmptyFileError) as exc:
        raise ExtractionError("The PDF could not be opened or read.") from exc

    text = "\n\n".join(pages).strip()
    if not text:
        raise ExtractionError("No readable text could be extracted from the PDF.")
    return text, "PDF Text + OCR" if used_ocr else "PDF Text"


def _read_image(file_path: str | Path) -> str:
    try:
        with Image.open(file_path) as image:
            width, height = image.size
            if width <= 0 or height <= 0 or width * height > MAX_IMAGE_PIXELS:
                raise ExtractionError("The image dimensions exceed the supported limit.")
            text = _ocr(image)
    except ExtractionError:
        raise
    except (OSError, UnidentifiedImageError, TesseractNotFoundError) as exc:
        raise ExtractionError("The image could not be opened or processed.") from exc
    if not text:
        raise ExtractionError("No readable text could be extracted from the image.")
    return text


def extract_text_from_pdf(file_path: str | Path) -> str:
    return _read_pdf(file_path)[0]


def extract_text_from_image(file_path: str | Path) -> str:
    return _read_image(file_path)


def find_value(patterns: list[str], text: str) -> str:
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
        if match:
            return match.group(1).strip(" :#\t-")
    return ""


def _parse_number(value: str) -> Decimal | None:
    cleaned = re.sub(
        r"(?i)\b(?:INR|USD|EUR|GBP|JPY|AUD|CAD|SGD|AED|CHF)\b", "", value
    )
    cleaned = re.sub(r"(?i)\bRs\.?\s*", "", cleaned)
    cleaned = re.sub(r"(?:US\$|₹|[$€£¥]|\s)", "", cleaned)
    negative = cleaned.startswith("(") and cleaned.endswith(")")
    cleaned = cleaned.strip("()")
    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        decimal_part = cleaned.rsplit(",", 1)[1]
        cleaned = cleaned.replace(",", "." if len(decimal_part) <= 2 else "")
    try:
        number = Decimal(cleaned)
    except (InvalidOperation, ValueError):
        return None
    if not number.is_finite():
        return None
    return -number if negative else number


def _number_text(value: Decimal | None) -> str | None:
    return format(value, "f") if value is not None else None


def _label_value(text: str, pattern: str) -> str:
    lines = text.splitlines()
    for index, line in enumerate(lines):
        match = re.match(pattern, line, re.IGNORECASE)
        if not match:
            continue
        value = match.group(1).strip(" \t:;,-")
        if value:
            return value
        for following in lines[index + 1 :]:
            following = following.strip()
            if not following:
                continue
            if re.match(r"^(?:invoice|date|total|subtotal)\b", following, re.I):
                break
            return following
    return ""


def _vendor_name(text: str) -> str:
    value = _label_value(
        text,
        r"^\s*(?:vendor|supplier|seller|issued\s+by|from)\s*(?:name)?\s*[:\-]\s*(.*)$",
    )
    if value:
        return value[:255]
    for line in text.splitlines():
        value = line.strip()
        if (
            value
            and len(value) <= 255
            and re.search(r"[A-Za-z]{2}", value)
            and not re.search(r"(?i)\b(?:invoice|email|phone|www\.)\b|@|https?://", value)
            and not re.search(r"\+?\d[\d ()-]{7,}", value)
        ):
            return value
    return ""


def _address_near_name(text: str, name: str, *, skip_labels: bool = False) -> str:
    if not name:
        return ""
    lines = [line.strip() for line in text.splitlines()]
    for index, line in enumerate(lines):
        if line.casefold() != name.casefold() and not line.casefold().endswith(
            f": {name}".casefold()
        ):
            continue
        for following in lines[index + 1 :]:
            if re.search(r"\b(?:item|description|product|service)\b", following, re.I):
                break
            if not following:
                continue
            if skip_labels and re.match(
                r"^(?:due\s+date|invoice\s+date|invoice\s+(?:number|no)|email|phone)\b",
                following,
                re.I,
            ):
                continue
            if re.search(
                r"\b(?:road|street|avenue|lane|bengaluru|bangalore|city|state|postal|zip|india)\b",
                following,
                re.I,
            ) or re.match(r"^\d", following):
                return following[:512]
        break
    return ""


def _currency(text: str) -> str | None:
    codes = ("INR", "USD", "EUR", "GBP", "JPY", "AUD", "CAD", "SGD", "AED", "CHF")
    match = re.search(r"\b(" + "|".join(codes) + r")\b", text, re.IGNORECASE)
    if match:
        return match.group(1).upper()
    if "₹" in text or re.search(r"\bRs\.?\b", text, re.I):
        return "INR"
    if "€" in text:
        return "EUR"
    if "£" in text:
        return "GBP"
    if "¥" in text:
        return "JPY"
    return None


def _amount_after_label(text: str, labels: str) -> Decimal | None:
    lines = text.splitlines()
    for index, line in enumerate(lines):
        match = re.match(rf"^\s*(?:{labels})\b(.*)$", line, re.I)
        if not match:
            continue
        remainder = re.sub(r"\(\s*\d+(?:[.,]\d+)?\s*%\s*\)", "", match.group(1))
        found = list(_MONEY_TOKEN.finditer(remainder))
        if found:
            amount = _parse_number(found[-1].group(0))
            if amount is not None:
                return amount
        for following in lines[index + 1 :]:
            following = following.strip()
            if not following:
                continue
            if _MONEY_TOKEN.fullmatch(following):
                return _parse_number(following)
            break
    return None


def _extract_items(text: str) -> list[dict[str, Any]]:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    header_index = next(
        (
            index
            for index, line in enumerate(lines)
            if re.search(r"\b(?:item|description|product|service)\b", line, re.I)
        ),
        None,
    )
    if header_index is None:
        return []
    summary = r"(?:sub\s*total|subtotal|tax|gst|vat|total|amount\s+due|balance\s+due)"
    items: list[dict[str, Any]] = []
    index = header_index + 1
    while index < len(lines):
        line = lines[index]
        if re.match(rf"^\s*{summary}\b", line, re.I):
            break
        if re.fullmatch(
            r"(?:item|description|quantity|qty|unit\s+price|amount)(?:\s*\([^)]*\))?",
            line,
            re.I,
        ):
            index += 1
            continue

        matches = list(_MONEY_TOKEN.finditer(line))
        if len(matches) >= 3:
            description = line[: matches[0].start()].strip(" \t:-")
            numbers = [_parse_number(match.group(0)) for match in matches[-3:]]
            if description and all(number is not None for number in numbers):
                quantity, unit_price, amount = numbers
                items.append({
                    "item_name": description[:512],
                    "quantity": _number_text(quantity),
                    "unit_price": _number_text(unit_price),
                    "amount": _number_text(amount),
                })
                index += 1
                continue

        if (
            index + 3 < len(lines)
            and not _MONEY_TOKEN.fullmatch(line)
            and all(_MONEY_TOKEN.fullmatch(lines[index + offset]) for offset in (1, 2, 3))
        ):
            quantity, unit_price, amount = [
                _parse_number(lines[index + offset]) for offset in (1, 2, 3)
            ]
            if all(number is not None for number in (quantity, unit_price, amount)):
                items.append({
                    "item_name": line[:512],
                    "quantity": _number_text(quantity),
                    "unit_price": _number_text(unit_price),
                    "amount": _number_text(amount),
                })
                index += 4
                continue
        index += 1
    return items


def _extract_invoice_fields(text: str, method: str) -> dict[str, Any]:
    invoice_number = _label_value(
        text,
        r"^\s*(?:invoice\s*(?:number|no\.?|#|id)|bill\s*(?:number|no\.?))\s*[:#\-]?\s*(.*)$",
    )
    invoice_date = _label_value(
        text,
        rf"^\s*(?:invoice\s*date|date\s*of\s*invoice)\s*[:\-]?\s*({_DATE})\b.*$",
    )
    vendor_name = _vendor_name(text)
    customer_name = _label_value(
        text,
        r"^\s*(?:bill\s*to|billed\s*to|customer|sold\s*to|ship\s*to)\s*[:\-]\s*(.*)$",
    )
    vendor_address = _label_value(
        text, r"^\s*(?:vendor|supplier|seller)\s+address\s*[:\-]\s*(.*)$"
    ) or _address_near_name(text, vendor_name)
    customer_address = _label_value(
        text, r"^\s*(?:customer|billing|bill-to|ship-to)\s+address\s*[:\-]\s*(.*)$"
    ) or _address_near_name(text, customer_name, skip_labels=True)
    vendor_tax_id = _label_value(
        text, r"^\s*(?:vendor\s+)?(?:gstin|tax\s*id|vat\s*(?:no|number))\s*[:#\-]?\s*(.*)$"
    )

    return {
        "invoice_number": invoice_number,
        "invoice_date": invoice_date,
        "vendor_name": vendor_name,
        "vendor_address": vendor_address,
        "vendor_tax_id": vendor_tax_id,
        "customer_name": customer_name,
        "customer_address": customer_address,
        "customer_tax_id": "",
        "subtotal": _number_text(_amount_after_label(text, r"(?:sub\s*total|subtotal)")),
        "tax_amount": _number_text(_amount_after_label(text, r"(?:tax|gst|vat|sales\s+tax)")),
        "total_amount": _number_text(_amount_after_label(
            text, r"(?:grand\s+total|total\s+amount|invoice\s+total|amount\s+due|balance\s+due|total)"
        )),
        "currency": _currency(text),
        "items": _extract_items(text),
        "raw_ocr_text": text,
        "extraction_method": method,
        "review_reasons": [],
        "needs_review": False,
    }


def extract_invoice(file_path: str | Path) -> dict[str, Any]:
    path = Path(file_path)
    if path.suffix.lower() == ".pdf":
        text, method = _read_pdf(path)
    elif path.suffix.lower() in {".png", ".jpg", ".jpeg"}:
        text, method = _read_image(path), "Image OCR"
    else:
        raise ExtractionError("Only PDF, PNG, JPG, and JPEG documents are supported.")
    return _extract_invoice_fields(text, method)
