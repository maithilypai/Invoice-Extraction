
import os
import re
from pathlib import Path
from decimal import Decimal, InvalidOperation

import pymupdf
import pytesseract
from PIL import Image


# Tesseract installation path
pytesseract.pytesseract.tesseract_cmd = os.getenv(
    "TESSERACT_CMD",
    r"C:\Program Files\Tesseract-OCR\tesseract.exe"
)


def extract_text_from_pdf(file_path):
    """Extract PDF text, using OCR for scanned pages."""
    extracted_pages = []

    with pymupdf.open(file_path) as pdf:
        for page in pdf:
            text = page.get_text("text").strip()

            if len(text) < 40:
                pix = page.get_pixmap(matrix=pymupdf.Matrix(2, 2))
                image = Image.frombytes(
                    "RGB",
                    [pix.width, pix.height],
                    pix.samples
                )
                text = pytesseract.image_to_string(image)

            extracted_pages.append(text)

    return "\n".join(extracted_pages)


def extract_text_from_image(file_path):
    """Extract text from invoice images."""
    with Image.open(file_path) as image:
        return pytesseract.image_to_string(image.convert("RGB"))


def find_value(patterns, text):
    """Find a value using a list of regular expressions."""
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
        if match:
            return match.group(1).strip(" :#\t-")
    return ""


def extract_invoice(file_path):
    """Extract basic invoice fields from a PDF or image."""

    file_path = Path(file_path)
    extension = file_path.suffix.lower()

    if extension == ".pdf":
        raw_text = extract_text_from_pdf(file_path)
        method = "pymupdf+tesseract"
    elif extension in {".png", ".jpg", ".jpeg"}:
        raw_text = extract_text_from_image(file_path)
        method = "tesseract"
    else:
        raise ValueError("Unsupported invoice file format")

    invoice_number = find_value([
        r"(?:invoice\s*(?:number|no\.?|#)|bill\s*(?:number|no\.?))\s*[:#-]?\s*([A-Z0-9/-]+)"
    ], raw_text)

    invoice_date = find_value([
        r"(?:invoice\s*date|bill\s*date|date)\s*[:#-]?\s*([0-9]{1,2}[/-][0-9]{1,2}[/-][0-9]{2,4}|[0-9]{4}-[0-9]{2}-[0-9]{2})"
    ], raw_text)

    vendor_tax_id = find_value([
        r"(?:GSTIN|GST\s*IN)\s*[:#-]?\s*([0-9A-Z]{15})"
    ], raw_text)

    subtotal = find_value([
        r"(?:subtotal|sub\s*total|taxable\s*value)\s*[:₹\s]*([0-9,]+(?:\.[0-9]{1,2})?)"
    ], raw_text)

    tax_amount = find_value([
        r"(?:total\s*tax|tax\s*amount|gst\s*amount)\s*[:₹\s]*([0-9,]+(?:\.[0-9]{1,2})?)"
    ], raw_text)

    total_amount = find_value([
        r"(?:grand\s*total|total\s*amount|invoice\s*total|amount\s*due)\s*[:₹\s]*([0-9,]+(?:\.[0-9]{1,2})?)"
    ], raw_text)

    vendor_name = ""
    customer_name = ""

    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    if lines:
        vendor_name = lines[0][:150]

    needs_review = not all([
        invoice_number,
        invoice_date,
        vendor_name,
        total_amount
    ])

    review_reasons = []
    for field, value in [
        ("invoice_number", invoice_number),
        ("invoice_date", invoice_date),
        ("vendor_name", vendor_name),
        ("total_amount", total_amount),
    ]:
        if not value:
            review_reasons.append(f"{field} could not be extracted reliably")

    return {
        "invoice_number": invoice_number,
        "invoice_date": invoice_date,
        "vendor_name": vendor_name,
        "vendor_address": "",
        "vendor_tax_id": vendor_tax_id,
        "customer_name": customer_name,
        "customer_address": "",
        "customer_tax_id": "",
        "subtotal": subtotal.replace(",", "") if subtotal else None,
        "tax_amount": tax_amount.replace(",", "") if tax_amount else None,
        "total_amount": total_amount.replace(",", "") if total_amount else None,
        "currency": "INR",
        "items": [],
        "raw_ocr_text": raw_text,
        "extraction_method": method,
        "needs_review": needs_review,
        "review_reasons": review_reasons,
    }
