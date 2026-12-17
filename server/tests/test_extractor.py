import shutil
import tempfile
import unittest
from pathlib import Path

import pymupdf
from PIL import Image, ImageDraw, ImageFont

from extractor import TESSERACT_CMD, extract_invoice


_TESSERACT_AVAILABLE = (
    Path(TESSERACT_CMD).is_file()
    if Path(TESSERACT_CMD).is_absolute()
    else shutil.which(TESSERACT_CMD) is not None
)


def _create_invoice_image(path: Path) -> None:
    image = Image.new("RGB", (1900, 1300), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(r"C:\Windows\Fonts\arial.ttf", 46)
    text = (
        "PYTHON OCR VENDOR",
        "Invoice Number: OCR-2026-001",
        "Invoice Date: 17-12-2026",
        "Bill To: OCR CUSTOMER",
        "Currency: INR",
        "Item Description",
        "Quantity",
        "Unit Price",
        "Amount",
        "OCR Service",
        "1",
        "25.00",
        "25.00",
        "Subtotal",
        "25.00",
        "GST 2.50",
        "Total Amount",
        "27.50",
    )
    for row, line in enumerate(text):
        draw.text((24, 12 + row * 68), line, fill="black", font=font)
    image.save(path)


class InvoiceExtractorTests(unittest.TestCase):
    def test_existing_sample_pdf_uses_native_text_extraction(self) -> None:
        sample = (
            Path(__file__).parent.parent
            / "uploads"
            / "sample_invoice_INV-2026-001.pdf"
        )
        result = extract_invoice(sample)
        self.assertEqual(result["extraction_method"], "PDF Text")
        self.assertEqual(result["invoice_number"], "INV-2026-001")
        self.assertEqual(result["vendor_name"], "ABC TECHNOLOGIES")
        self.assertEqual(result["subtotal"], "3500.00")
        self.assertEqual(result["tax_amount"], "350.00")
        self.assertEqual(result["total_amount"], "3850.00")
        self.assertEqual(len(result["items"]), 2)

    @unittest.skipUnless(_TESSERACT_AVAILABLE, "Tesseract is not installed")
    def test_image_uses_tesseract_ocr_without_inventing_missing_totals(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            image_path = Path(temporary_directory) / "invoice.png"
            _create_invoice_image(image_path)
            result = extract_invoice(image_path)

        self.assertEqual(result["extraction_method"], "Image OCR")
        self.assertEqual(result["invoice_number"], "OCR-2026-001")
        self.assertEqual(result["vendor_name"], "PYTHON OCR VENDOR")
        self.assertEqual(result["customer_name"], "OCR CUSTOMER")
        self.assertEqual(result["currency"], "INR")
        self.assertEqual(result["subtotal"], "25.00")
        self.assertEqual(result["tax_amount"], "2.50")
        self.assertEqual(result["total_amount"], "27.50")

    @unittest.skipUnless(_TESSERACT_AVAILABLE, "Tesseract is not installed")
    def test_scanned_pdf_uses_ocr_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            image_path = Path(temporary_directory) / "scan.png"
            pdf_path = Path(temporary_directory) / "scanned-invoice.pdf"
            _create_invoice_image(image_path)
            with pymupdf.open() as document:
                page = document.new_page(width=450, height=270)
                page.insert_image(page.rect, filename=str(image_path))
                document.save(pdf_path)
            result = extract_invoice(pdf_path)

        self.assertEqual(result["extraction_method"], "PDF Text + OCR")
        self.assertEqual(result["invoice_number"], "OCR-2026-001")
        self.assertEqual(result["total_amount"], "27.50")


if __name__ == "__main__":
    unittest.main()
