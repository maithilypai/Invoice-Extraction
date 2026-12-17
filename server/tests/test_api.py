import io
import os
import tempfile
import unittest
from pathlib import Path
from typing import Any

from PIL import Image

os.environ["APP_ENV"] = "test"

import app as invoice_app
from database import get_engine, reset_engine
from models import Base


class InvoiceApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.upload_dir = Path(self.temp_dir.name) / "uploads"
        self.upload_dir.mkdir()
        invoice_app.UPLOAD_FOLDER = self.upload_dir
        os.environ["APP_ENV"] = "test"
        os.environ["DATABASE_URL"] = "sqlite:///:memory:"
        os.environ["AUTOMATION_SHARED_SECRET"] = "test-secret"
        self.dispatch_calls = []
        self.original_dispatch = invoice_app._dispatch_job
        invoice_app._dispatch_job = self.dispatch_calls.append
        reset_engine()
        Base.metadata.create_all(get_engine())
        invoice_app.app.config.update(TESTING=True)
        self.client = invoice_app.app.test_client()

    def tearDown(self) -> None:
        invoice_app._dispatch_job = self.original_dispatch
        reset_engine()
        os.environ.pop("DATABASE_URL", None)
        os.environ.pop("AUTOMATION_SHARED_SECRET", None)
        os.environ.pop("APP_ENV", None)
        self.temp_dir.cleanup()

    def upload_pdf(self, filename: str = "invoice.pdf") -> dict:
        response = self.client.post(
            "/api/upload",
            data={"file": (io.BytesIO(b"%PDF-1.7\n" + filename.encode()), filename)},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 201, response.get_json())
        return response.get_json()["job"]

    def valid_invoice(self, file_name: str) -> dict:
        return {
            "invoice_number": "INV-TEST-100",
            "invoice_date": "17-12-2026",
            "vendor_name": "Example Supplies",
            "customer_name": "Example College",
            "items": [
                {
                    "item_name": "Notebook",
                    "quantity": 2,
                    "unit_price": 50,
                    "amount": 100,
                }
            ],
            "subtotal": 100,
            "tax_amount": 18,
            "total_amount": 118,
            "currency": "INR",
            "file_name": file_name,
            "raw_ocr_text": "invoice text",
            "extraction_method": "PDF Text",
            "review_reasons": [],
            "needs_review": False,
        }

    def post_result(self, job: dict, invoice: dict) -> Any:
        return self.client.post(
            "/api/automation/results",
            json={"job_id": job["job_id"], "invoice": invoice},
            headers={"X-Automation-Secret": "test-secret"},
        )

    def test_health_and_upload_status_are_persistent_and_path_safe(self) -> None:
        health = self.client.get("/api/health")
        self.assertEqual(health.status_code, 200)
        job = self.upload_pdf()
        self.assertEqual(job["status"], "Processing")
        self.assertEqual(len(self.dispatch_calls), 1)
        self.assertNotIn("file_path", job)
        status = self.client.get(f"/api/processing/{job['job_id']}")
        self.assertEqual(status.status_code, 200)
        self.assertEqual(status.get_json()["status"], "Processing")

    def test_upload_preflight_allows_configured_frontend_origin(self) -> None:
        response = self.client.options(
            "/api/upload",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "POST",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.headers.get("Access-Control-Allow-Origin"),
            "http://localhost:5173",
        )
        self.assertIn("POST", response.headers.get("Access-Control-Allow-Methods", ""))

    def test_invalid_pdf_fails_without_fabricating_an_invoice(self) -> None:
        job = self.upload_pdf()
        invoice_app._run_automation(job["job_id"])
        status = self.client.get(f"/api/processing/{job['job_id']}").get_json()
        self.assertEqual(status["status"], "Failed")
        self.assertIn("extraction", status["message"].lower())
        self.assertEqual(self.client.get("/api/invoices").get_json()["total"], 0)

    def test_sample_pdf_upload_extracts_and_persists_invoice(self) -> None:
        sample_path = Path(__file__).parent.parent / "uploads" / "sample_invoice_INV-2026-001.pdf"
        with sample_path.open("rb") as sample:
            response = self.client.post(
                "/api/upload",
                data={"file": (sample, "sample-invoice.pdf")},
                content_type="multipart/form-data",
            )
        self.assertEqual(response.status_code, 201, response.get_json())
        job = response.get_json()["job"]
        invoice_app._run_automation(job["job_id"])
        completed = self.client.get(f"/api/processing/{job['job_id']}").get_json()
        self.assertEqual(completed["status"], "Processed")
        invoice = completed["invoice"]
        self.assertEqual(invoice["invoice_number"], "INV-2026-001")
        self.assertEqual(invoice["invoice_date"], "17-12-2026")
        self.assertEqual(invoice["vendor_name"], "ABC TECHNOLOGIES")
        self.assertEqual(invoice["customer_name"], "Canara Engineering College")
        self.assertEqual(invoice["currency"], "INR")
        self.assertEqual(invoice["subtotal"], 3500.0)
        self.assertEqual(invoice["tax_amount"], 350.0)
        self.assertEqual(invoice["total_amount"], 3850.0)
        self.assertEqual(len(invoice["items"]), 2)
        self.assertTrue(invoice["raw_ocr_text"])
        self.assertEqual(invoice["extraction_method"], "PDF Text")

    def test_image_upload_creates_a_processing_job(self) -> None:
        image = Image.new("RGB", (10, 10), "white")
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        buffer.seek(0)
        response = self.client.post(
            "/api/upload",
            data={"file": (buffer, "invoice.png")},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 201, response.get_json())
        self.assertEqual(response.get_json()["job"]["status"], "Processing")
        self.assertEqual(len(self.dispatch_calls), 1)

    def test_reuploading_same_document_reuses_job_and_does_not_create_a_second_file(self) -> None:
        first = self.upload_pdf("same.pdf")
        repeated = self.upload_pdf("same.pdf")
        self.assertEqual(first["job_id"], repeated["job_id"])
        self.assertEqual(len(list(self.upload_dir.iterdir())), 1)

    def test_callback_authentication_validation_and_idempotency(self) -> None:
        job = self.upload_pdf()
        payload = self.valid_invoice(job["filename"])
        rejected = self.client.post(
            "/api/automation/results",
            json={"job_id": job["job_id"], "invoice": payload},
        )
        self.assertEqual(rejected.status_code, 401)

        created = self.post_result(job, payload)
        self.assertEqual(created.status_code, 201, created.get_json())
        invoice_id = created.get_json()["invoice"]["id"]
        duplicate = self.client.post(
            "/api/extraction/results",
            json={"job_id": job["job_id"], "invoice": payload},
            headers={"X-Extraction-Secret": "test-secret"},
        )
        self.assertEqual(duplicate.status_code, 200)
        self.assertTrue(duplicate.get_json()["duplicate"])
        records = self.client.get("/api/invoices").get_json()["invoices"]
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["id"], invoice_id)
        self.assertEqual(records[0]["status"], "Processed")

    def test_correction_preserves_omitted_fields_and_revalidates(self) -> None:
        job = self.upload_pdf()
        result = self.post_result(job, self.valid_invoice(job["filename"]))
        invoice = result.get_json()["invoice"]
        response = self.client.patch(
            f"/api/invoices/{invoice['id']}",
            json={"vendor_name": "Corrected Supplies"},
        )
        self.assertEqual(response.status_code, 200, response.get_json())
        corrected = response.get_json()["invoice"]
        self.assertEqual(corrected["vendor_name"], "Corrected Supplies")
        self.assertEqual(corrected["raw_ocr_text"], "invoice text")
        self.assertEqual(corrected["total_amount"], 118.0)
        self.assertEqual(corrected["status"], "Processed")

    def test_missing_fields_and_ambiguous_dates_require_review(self) -> None:
        job = self.upload_pdf()
        payload = self.valid_invoice(job["filename"])
        payload["invoice_date"] = "03/04/2026"
        payload["items"][0]["unit_price"] = None
        result = self.post_result(job, payload)
        self.assertEqual(result.status_code, 201, result.get_json())
        invoice = result.get_json()["invoice"]
        self.assertEqual(invoice["status"], "Needs Review")
        self.assertIn("invoice_date_uncertain", invoice["review_reasons"])
        self.assertIn("items", invoice["review_reasons"])

    def test_missing_currency_is_not_reported_as_a_known_value(self) -> None:
        job = self.upload_pdf()
        payload = self.valid_invoice(job["filename"])
        payload["currency"] = None
        result = self.post_result(job, payload)
        self.assertEqual(result.status_code, 201, result.get_json())
        invoice = result.get_json()["invoice"]
        self.assertEqual(invoice["status"], "Needs Review")
        self.assertEqual(invoice["currency"], "")
        self.assertIn("currency", invoice["review_reasons"])
        corrected = self.client.patch(
            f"/api/invoices/{invoice['id']}",
            json={"currency": "USD"},
        )
        self.assertEqual(corrected.status_code, 200, corrected.get_json())
        self.assertEqual(corrected.get_json()["invoice"]["currency"], "USD")
        self.assertNotIn("currency", corrected.get_json()["invoice"]["review_reasons"])

    def test_search_filter_csv_and_document_access(self) -> None:
        job = self.upload_pdf()
        result = self.post_result(job, self.valid_invoice(job["filename"]))
        invoice = result.get_json()["invoice"]
        filtered = self.client.get("/api/invoices?q=Example&status=Processed&page_size=1")
        self.assertEqual(filtered.status_code, 200)
        self.assertEqual(filtered.get_json()["total"], 1)
        csv_response = self.client.get("/api/invoices/export.csv")
        self.assertEqual(csv_response.status_code, 200)
        self.assertIn(b"INV-TEST-100", csv_response.data)
        document = self.client.get(f"/api/invoices/{invoice['id']}/file")
        self.assertEqual(document.status_code, 200)
        self.assertEqual(document.data, b"%PDF-1.7\ninvoice.pdf")
        document.close()
        report = self.client.get("/api/reports")
        self.assertEqual(report.get_json()["invoice_count"], 1)

    def test_duplicate_invoice_identity_is_not_inserted(self) -> None:
        first_job = self.upload_pdf("first.pdf")
        first_result = self.post_result(first_job, self.valid_invoice(first_job["filename"]))
        self.assertEqual(first_result.status_code, 201)
        second_job = self.upload_pdf("second.pdf")
        second_payload = self.valid_invoice(second_job["filename"])
        duplicate = self.post_result(second_job, second_payload)
        self.assertEqual(duplicate.status_code, 200)
        self.assertTrue(duplicate.get_json()["duplicate"])
        self.assertEqual(len(self.client.get("/api/invoices").get_json()["invoices"]), 1)

    def test_upload_rejects_mismatched_content_and_oversized_file(self) -> None:
        invalid = self.client.post(
            "/api/upload",
            data={"file": (io.BytesIO(b"not a pdf"), "wrong.pdf")},
            content_type="multipart/form-data",
        )
        self.assertEqual(invalid.status_code, 400)
        oversized = self.client.post(
            "/api/upload",
            data={"file": (io.BytesIO(b"%PDF-" + b"x" * (25 * 1024 * 1024)), "large.pdf")},
            content_type="multipart/form-data",
        )
        self.assertEqual(oversized.status_code, 400)


if __name__ == "__main__":
    unittest.main()
