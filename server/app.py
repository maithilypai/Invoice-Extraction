import csv
import hashlib
import hmac
import io
import math
import os
import re
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
from sqlalchemy import func, inspect, or_, select, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from werkzeug.utils import secure_filename

from database import get_engine, new_session
from extractor import ExtractionError, extract_invoice
from models import Base, Invoice, InvoiceItem, InvoiceValidation, ProcessingJob, utcnow


BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

app = Flask(__name__)
allowed_origins = [
    origin.strip().rstrip("/")
    for origin in os.environ.get(
        "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",")
    if origin.strip().rstrip("/")
]
CORS(
    app,
    resources={
        r"/*": {
            "origins": allowed_origins,
            "methods": ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            "allow_headers": [
                "Content-Type",
                "Authorization",
                "X-Extraction-Secret",
                "X-Automation-Secret",
            ],
            "max_age": 600,
        }
    },
)

UPLOAD_FOLDER = BASE_DIR / "uploads"
DATA_FILE = BASE_DIR / "data.json"
ALLOWED_EXTENSIONS = {"pdf", "png", "jpg", "jpeg"}
MAX_UPLOAD_BYTES = 25 * 1024 * 1024
MAX_REQUEST_BYTES = 100 * 1024 * 1024
MAX_BATCH_FILES = 10
MANAGED_REVIEW_REASONS = {
    "invoice_number",
    "invoice_date",
    "invoice_date_uncertain",
    "vendor_name",
    "customer_name",
    "subtotal",
    "tax_amount",
    "total_amount",
    "currency",
    "items",
    "amounts_consistency",
    "item_totals_consistency",
    "manual_review",
}
UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)
app.config["MAX_CONTENT_LENGTH"] = MAX_REQUEST_BYTES
executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="invoice-extraction")


class InvoiceDuplicateConflict(Exception):
    pass


@contextmanager
def database_session():
    session = new_session()
    try:
        with session.begin():
            yield session
    finally:
        session.close()


def _iso(value: datetime | date | None) -> str | None:
    return value.isoformat() if value is not None else None


def _as_float(value: Decimal | None) -> float | None:
    return float(value) if value is not None else None


def _invoice_json(invoice: Invoice) -> dict[str, Any]:
    return {
        "id": invoice.id,
        "invoice_number": invoice.invoice_number or "",
        "invoice_date": invoice.invoice_date_text
        or (invoice.invoice_date.isoformat() if invoice.invoice_date else ""),
        "vendor_name": invoice.vendor_name,
        "vendor_address": invoice.vendor_address,
        "vendor_tax_id": invoice.vendor_tax_id,
        "customer_name": invoice.customer_name,
        "customer_address": invoice.customer_address,
        "customer_tax_id": invoice.customer_tax_id,
        "items": [
            {
                "item_name": item.item_name,
                "description": item.item_name,
                "quantity": _as_float(item.quantity),
                "unit_price": _as_float(item.unit_price),
                "amount": _as_float(item.amount),
            }
            for item in invoice.items
        ],
        "subtotal": _as_float(invoice.subtotal),
        "tax_amount": _as_float(invoice.tax_amount),
        "total_amount": _as_float(invoice.total_amount),
        "currency": "" if "currency" in (invoice.review_reasons or []) else invoice.currency,
        "file_name": invoice.original_filename,
        "file_url": f"/api/invoices/{invoice.id}/file" if invoice.stored_filename else None,
        "raw_ocr_text": invoice.raw_ocr_text,
        "extraction_method": invoice.extraction_method,
        "review_reasons": list(invoice.review_reasons or []),
        "validation": dict(invoice.validation or {}),
        "status": invoice.status,
        "needs_review": invoice.needs_review,
        "created_at": _iso(invoice.created_at),
        "updated_at": _iso(invoice.updated_at),
    }


def _job_json(job: ProcessingJob) -> dict[str, Any]:
    invoice = _invoice_json(job.invoice) if job.invoice else None
    status = {
        "queued": "Processing",
        "processing": "Processing",
        "awaiting_callback": "Processing",
        "processed": "Processed",
        "needs_review": "Needs Review",
        "duplicate": job.invoice.status if job.invoice else "Failed",
        "failed": "Failed",
    }.get(job.status, "Failed")
    return {
        "job_id": job.id,
        "filename": job.filename,
        "status": status,
        "message": job.message,
        "error_message": job.error_message,
        "file_url": f"/api/processing/{job.id}/file",
        "invoice": invoice,
        "created_at": _iso(job.created_at),
        "updated_at": _iso(job.updated_at),
    }


def _safe_decimal(value: Any, field: str, *, quantity: bool = False) -> Decimal | None:
    if value in (None, ""):
        return None
    if isinstance(value, bool):
        raise ValueError(f"{field} must be a number or null")
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"{field} must be a number or null") from exc
    if not number.is_finite():
        raise ValueError(f"{field} must be finite")
    maximum = Decimal("999999999999.999") if quantity else Decimal("9999999999999.99")
    if abs(number) > maximum:
        raise ValueError(f"{field} is outside the supported range")
    return number.quantize(Decimal("0.001" if quantity else "0.01"))


def _parse_invoice_date(value: str) -> tuple[date | None, bool]:
    formats = (
        "%Y-%m-%d",
        "%d-%m-%Y",
        "%d/%m/%Y",
        "%d-%m-%y",
        "%d/%m/%y",
        "%d %b %Y",
        "%d %B %Y",
        "%B %d, %Y",
        "%b %d, %Y",
        "%m/%d/%Y",
        "%m-%d-%Y",
        "%m/%d/%y",
        "%m-%d-%y",
    )
    for date_format in formats:
        try:
            parsed = datetime.strptime(value.strip(), date_format).date()
            match = re.fullmatch(r"(\d{1,2})[/-](\d{1,2})[/-]\d{2,4}", value.strip())
            ambiguous = bool(
                match
                and int(match.group(1)) <= 12
                and int(match.group(2)) <= 12
                and int(match.group(1)) != int(match.group(2))
            )
            return parsed, ambiguous
        except ValueError:
            continue
    return None, False


def _business_key(invoice_number: str, vendor_name: str) -> str | None:
    normalized_number = re.sub(r"\s+", " ", invoice_number).strip().casefold()
    normalized_vendor = re.sub(r"\s+", " ", vendor_name).strip().casefold()
    if not normalized_number or not normalized_vendor:
        return None
    source = f"{normalized_vendor}\x00{normalized_number}".encode("utf-8")
    return hashlib.sha256(source).hexdigest()


def _validate_invoice(
    invoice: Invoice,
    requested_review: bool = False,
    *,
    currency_uncertain: bool = False,
) -> None:
    reasons = [
        reason
        for reason in (invoice.review_reasons or [])
        if reason not in MANAGED_REVIEW_REASONS
    ]
    for field in ("invoice_number", "invoice_date", "vendor_name", "customer_name"):
        value = invoice.invoice_date if field == "invoice_date" else getattr(invoice, field)
        if not value:
            reasons.append(field)
    _, ambiguous_date = _parse_invoice_date(invoice.invoice_date_text)
    if invoice.invoice_date_text and (invoice.invoice_date is None or ambiguous_date):
        reasons.append("invoice_date_uncertain")
    item_details_missing = any(
        not item.item_name
        or item.quantity is None
        or item.unit_price is None
        or item.amount is None
        for item in invoice.items
    )
    if not invoice.items or item_details_missing:
        reasons.append("items")
    if currency_uncertain:
        reasons.append("currency")
    for field in ("subtotal", "tax_amount", "total_amount"):
        if getattr(invoice, field) is None:
            reasons.append(field)

    amounts_consistent = None
    if all(
        getattr(invoice, field) is not None
        for field in ("subtotal", "tax_amount", "total_amount")
    ):
        amounts_consistent = abs(
            invoice.subtotal + invoice.tax_amount - invoice.total_amount
        ) <= Decimal("0.02")
        if not amounts_consistent:
            reasons.append("amounts_consistency")

    item_totals_consistent = None
    item_amounts = [item.amount for item in invoice.items]
    for item in invoice.items:
        if (
            item.quantity is not None
            and item.unit_price is not None
            and item.amount is not None
            and abs(item.quantity * item.unit_price - item.amount) > Decimal("0.02")
        ):
            item_totals_consistent = False
            reasons.append("item_totals_consistency")
    if invoice.subtotal is not None and item_amounts and all(
        amount is not None for amount in item_amounts
    ):
        subtotal_consistent = (
            abs(sum(item_amounts, Decimal("0")) - invoice.subtotal) <= Decimal("0.02")
        )
        item_totals_consistent = (
            subtotal_consistent
            if item_totals_consistent is None
            else item_totals_consistent and subtotal_consistent
        )
        if not subtotal_consistent:
            reasons.append("item_totals_consistency")

    if requested_review and not reasons:
        reasons.append("manual_review")
    reasons = list(dict.fromkeys(reasons))
    invoice.review_reasons = reasons
    invoice.needs_review = bool(reasons)
    invoice.status = "Needs Review" if invoice.needs_review else "Processed"
    invoice.validation = {
        "missing_or_uncertain_fields": reasons,
        "amounts_consistent": amounts_consistent,
        "item_totals_consistent": item_totals_consistent,
    }


def _normalize_invoice(
    payload: dict[str, Any],
    existing: Invoice | None = None,
    *,
    stored_filename: str | None = None,
    original_filename: str | None = None,
    file_sha256: str | None = None,
) -> Invoice:
    if not isinstance(payload, dict):
        raise ValueError("Request body must be a JSON object")

    invoice = existing or Invoice(id=str(uuid.uuid4()))
    text_fields = {
        "invoice_number": 191,
        "vendor_name": 255,
        "vendor_address": 512,
        "vendor_tax_id": 64,
        "customer_name": 255,
        "customer_address": 512,
        "customer_tax_id": 64,
        "raw_ocr_text": None,
        "extraction_method": 60,
    }
    for field, max_length in text_fields.items():
        if field in payload:
            value = payload[field]
            if value is None:
                value = ""
            if not isinstance(value, str):
                raise ValueError(f"{field} must be a string")
            value = value.strip() if field != "raw_ocr_text" else value
            if max_length and len(value) > max_length:
                raise ValueError(f"{field} must not exceed {max_length} characters")
            setattr(invoice, field, value)
        elif existing is None and getattr(invoice, field, None) is None:
            setattr(invoice, field, "")

    if "invoice_date" in payload:
        date_text = payload["invoice_date"]
        if date_text is None:
            date_text = ""
        if not isinstance(date_text, str):
            raise ValueError("invoice_date must be a string")
        invoice.invoice_date_text = date_text.strip()
        invoice.invoice_date, _ = _parse_invoice_date(invoice.invoice_date_text)
    elif existing is None:
        invoice.invoice_date_text = ""
        invoice.invoice_date = None

    for field in ("subtotal", "tax_amount", "total_amount"):
        if field in payload:
            setattr(invoice, field, _safe_decimal(payload[field], field))
        elif existing is None:
            setattr(invoice, field, None)

    currency_uncertain = False
    if "currency" in payload:
        currency = payload["currency"]
        if currency in (None, ""):
            currency_uncertain = True
            if existing is None:
                invoice.currency = "INR"
        elif not isinstance(currency, str) or not re.fullmatch(r"[A-Za-z]{3}", currency):
            raise ValueError("currency must be a three-letter currency code")
        else:
            invoice.currency = currency.upper()
    elif existing is None:
        invoice.currency = "INR"
        currency_uncertain = True
    elif "currency" in (existing.review_reasons or []):
        currency_uncertain = True

    if "items" in payload:
        raw_items = payload["items"]
        if not isinstance(raw_items, list):
            raise ValueError("items must be a list")
        if len(raw_items) > 500:
            raise ValueError("items must contain no more than 500 entries")
        normalized_items: list[InvoiceItem] = []
        for index, raw_item in enumerate(raw_items):
            if not isinstance(raw_item, dict):
                raise ValueError(f"items[{index}] must be an object")
            item_name = raw_item.get("item_name", raw_item.get("description", ""))
            if item_name is None:
                item_name = ""
            if not isinstance(item_name, str):
                raise ValueError(f"items[{index}].item_name must be a string")
            if len(item_name) > 512:
                raise ValueError(f"items[{index}].item_name must not exceed 512 characters")
            normalized_items.append(
                InvoiceItem(
                    position=index,
                    item_name=item_name.strip(),
                    quantity=_safe_decimal(
                        raw_item.get("quantity"), f"items[{index}].quantity", quantity=True
                    ),
                    unit_price=_safe_decimal(
                        raw_item.get("unit_price"), f"items[{index}].unit_price"
                    ),
                    amount=_safe_decimal(
                        raw_item.get("amount"), f"items[{index}].amount"
                    ),
                )
            )
        invoice.items = normalized_items
    elif existing is None:
        invoice.items = []

    requested_review_value = payload.get("needs_review", False)
    if not isinstance(requested_review_value, bool):
        raise ValueError("needs_review must be a boolean")
    reasons = payload.get("review_reasons", existing.review_reasons if existing else [])
    if not isinstance(reasons, list) or any(not isinstance(reason, str) for reason in reasons):
        raise ValueError("review_reasons must be a list of strings")
    invoice.review_reasons = list(reasons)
    requested_review = requested_review_value and "manual_review" in reasons
    if "raw_ocr_text" not in payload and existing is None:
        invoice.raw_ocr_text = ""
    if stored_filename is not None:
        invoice.stored_filename = stored_filename
    elif existing is None:
        invoice.stored_filename = ""
    if original_filename is not None:
        invoice.original_filename = original_filename
    elif "file_name" in payload and existing is None:
        file_name = payload["file_name"]
        if not isinstance(file_name, str):
            raise ValueError("file_name must be a string")
        invoice.original_filename = secure_filename(file_name)[:255]
    elif existing is None:
        invoice.original_filename = ""
    if file_sha256 is not None:
        invoice.file_sha256 = file_sha256
    if existing is None or any(field in payload for field in ("invoice_number", "vendor_name")):
        invoice.business_key = _business_key(invoice.invoice_number or "", invoice.vendor_name)

    _validate_invoice(invoice, requested_review, currency_uncertain=currency_uncertain)
    return invoice


def _allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def _file_signature_matches(extension: str, header: bytes) -> bool:
    if extension == "pdf":
        return header.startswith(b"%PDF-")
    if extension == "png":
        return header.startswith(b"\x89PNG\r\n\x1a\n")
    if extension in {"jpg", "jpeg"}:
        return header.startswith(b"\xff\xd8\xff")
    return False


def _save_upload(upload: Any) -> tuple[str, str, str, int]:
    original_name = secure_filename(upload.filename or "")
    if not original_name or not _allowed_file(original_name):
        raise ValueError("Unsupported or invalid filename")
    extension = original_name.rsplit(".", 1)[1].lower()
    header = upload.stream.read(8)
    upload.stream.seek(0)
    if not _file_signature_matches(extension, header):
        raise ValueError("File contents do not match the selected PDF or image format")

    stem, suffix = os.path.splitext(original_name)
    stored_name = f"{stem[:120]}-{uuid.uuid4().hex}{suffix.lower()}"
    destination = UPLOAD_FOLDER / stored_name
    digest = hashlib.sha256()
    total = 0
    try:
        with destination.open("xb") as target:
            while True:
                chunk = upload.stream.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_UPLOAD_BYTES:
                    raise ValueError("Each uploaded file must be 25 MB or smaller")
                digest.update(chunk)
                target.write(chunk)
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    if total == 0:
        destination.unlink(missing_ok=True)
        raise ValueError("The uploaded file is empty")
    return original_name, stored_name, digest.hexdigest(), total


def _set_job_state(
    job_id: str,
    status: str,
    message: str,
    *,
    error_code: str | None = None,
    error_message: str | None = None,
    process_id: int | None = None,
    completed: bool = False,
) -> None:
    with database_session() as session:
        job = session.get(ProcessingJob, job_id)
        if job is None:
            return
        if job.status in {"processed", "needs_review", "duplicate"}:
            return
        job.status = status
        job.message = message
        job.error_code = error_code
        job.error_message = error_message
        job.process_id = process_id
        job.updated_at = utcnow()
        if completed:
            job.completed_at = utcnow()


def _save_job_result(job_id: str, invoice_payload: dict[str, Any]) -> tuple[dict[str, Any], int]:
    try:
        with database_session() as session:
            job = _job_by_id(session, job_id)
            if job is None:
                raise LookupError("Processing job not found")
            if job.status in {"processed", "needs_review", "duplicate"} and job.invoice:
                return {
                    "message": "This job already has a saved result",
                    "invoice": _invoice_json(job.invoice),
                    "duplicate": True,
                }, 200

            record = _normalize_invoice(
                invoice_payload,
                stored_filename=job.stored_filename,
                original_filename=job.filename,
                file_sha256=job.source_sha256,
            )
            duplicate = _invoice_duplicate(
                session,
                file_sha256=record.file_sha256,
                business_key=record.business_key,
            )
            if duplicate is not None:
                job.invoice = duplicate
                job.status = "duplicate"
                job.message = "This invoice already exists; the existing record was kept."
                job.completed_at = utcnow()
                job.updated_at = utcnow()
                return {
                    "message": job.message,
                    "invoice": _invoice_json(duplicate),
                    "duplicate": True,
                }, 200

            session.add(record)
            session.flush()
            session.add(
                InvoiceValidation(
                    invoice_id=record.id,
                    missing_or_uncertain_fields=record.validation["missing_or_uncertain_fields"],
                    amounts_consistent=record.validation["amounts_consistent"],
                    item_totals_consistent=record.validation["item_totals_consistent"],
                )
            )
            job.invoice = record
            job.status = "needs_review" if record.needs_review else "processed"
            job.message = (
                "Extraction saved. Review fields flagged as missing or inconsistent."
                if record.needs_review
                else "Invoice extracted and saved successfully."
            )
            job.error_code = None
            job.error_message = None
            job.completed_at = utcnow()
            job.updated_at = utcnow()
            return {"message": "Invoice saved successfully", "invoice": _invoice_json(record)}, 201
    except IntegrityError:
        with database_session() as session:
            job = session.get(ProcessingJob, job_id)
            duplicate = _invoice_duplicate(
                session,
                file_sha256=job.source_sha256 if job else None,
                business_key=_business_key(
                    invoice_payload.get("invoice_number", ""),
                    invoice_payload.get("vendor_name", ""),
                ),
            )
            if duplicate is not None:
                if job is not None:
                    job.invoice = duplicate
                    job.status = "duplicate"
                    job.message = "This invoice already exists; the existing record was kept."
                    job.completed_at = utcnow()
                    job.updated_at = utcnow()
                return {
                    "message": "Duplicate invoice; the existing record was kept",
                    "invoice": _invoice_json(duplicate),
                    "duplicate": True,
                }, 200
        raise


def _run_automation(job_id: str) -> None:
    try:
        with database_session() as session:
            job = _job_by_id(session, job_id)
            if job is None or job.status != "queued":
                return
            job.status = "processing"
            job.started_at = utcnow()
            job.message = "Invoice processing has started."
            job.updated_at = utcnow()
            stored_filename = job.stored_filename

        try:
            upload_root = UPLOAD_FOLDER.resolve(strict=True)
            stored_path = (upload_root / stored_filename).resolve(strict=True)
            stored_path.relative_to(upload_root)
            if not stored_path.is_file():
                raise OSError("Uploaded document is not a regular file")
        except (OSError, ValueError) as exc:
            raise ExtractionError("The uploaded document is no longer available.") from exc

        extracted = extract_invoice(stored_path)
        _save_job_result(job_id, extracted)
    except ExtractionError as exc:
        app.logger.info("Invoice extraction failed for job %s: %s", job_id, exc)
        _set_job_state(
            job_id,
            "failed",
            "Invoice extraction could not be completed.",
            error_code="extraction_error",
            error_message=str(exc),
            completed=True,
        )
    except (LookupError, ValueError) as exc:
        app.logger.exception("Invoice result could not be saved for job %s", job_id)
        _set_job_state(
            job_id,
            "failed",
            "Invoice extraction completed, but its results could not be saved.",
            error_code="result_save_error",
            error_message=str(exc),
            completed=True,
        )
    except (OSError, SQLAlchemyError, RuntimeError) as exc:
        app.logger.exception("Invoice processing failed for job %s", job_id)
        try:
            _set_job_state(
                job_id,
                "failed",
                "Invoice processing failed because the processing service is unavailable.",
                error_code="processing_service_error",
                error_message=str(exc),
                completed=True,
            )
        except SQLAlchemyError:
            app.logger.exception("Could not save processing status for job %s", job_id)
    except Exception as exc:
        app.logger.exception("Unexpected invoice processing failure for job %s", job_id)
        try:
            _set_job_state(
                job_id,
                "failed",
                "Invoice processing failed unexpectedly.",
                error_code="processing_error",
                error_message="The extraction service encountered an unexpected error.",
                completed=True,
            )
        except SQLAlchemyError:
            app.logger.exception("Could not save processing status for job %s", job_id)


def _dispatch_job(job_id: str) -> None:
    try:
        executor.submit(_run_automation, job_id)
    except RuntimeError as exc:
        _set_job_state(
            job_id,
            "failed",
            "Invoice processing could not be queued.",
            error_code="queue_error",
            error_message=str(exc),
            completed=True,
        )


def _invoice_duplicate(
    session: Any,
    *,
    file_sha256: str | None,
    business_key: str | None,
    excluded_id: str | None = None,
) -> Invoice | None:
    conditions = []
    if file_sha256:
        conditions.append(Invoice.file_sha256 == file_sha256)
    if business_key:
        conditions.append(Invoice.business_key == business_key)
    if not conditions:
        return None
    statement = select(Invoice).where(or_(*conditions))
    if excluded_id:
        statement = statement.where(Invoice.id != excluded_id)
    return session.scalar(statement.limit(1))


def _job_by_id(session: Any, job_id: str) -> ProcessingJob | None:
    return session.scalar(
        select(ProcessingJob).where(ProcessingJob.id == job_id).with_for_update()
    )


def _extraction_callback_secret_valid() -> bool:
    configured_secret = os.environ.get(
        "AUTOMATION_SHARED_SECRET", os.environ.get("EXTRACTION_CALLBACK_SECRET", "")
    )
    supplied_secret = request.headers.get(
        "X-Extraction-Secret", request.headers.get("X-Automation-Secret", "")
    )
    return bool(configured_secret) and hmac.compare_digest(configured_secret, supplied_secret)


@app.errorhandler(413)
def request_too_large(_error: Exception) -> tuple[Any, int]:
    return jsonify({"error": "The upload request exceeds the 100 MB total limit"}), 413


@app.errorhandler(SQLAlchemyError)
def database_error(error: SQLAlchemyError) -> tuple[Any, int]:
    app.logger.exception("Database request failed")
    return jsonify({"error": "The database request failed; check the MySQL service and schema"}), 503


@app.errorhandler(RuntimeError)
def database_configuration_error(error: RuntimeError) -> tuple[Any, int]:
    app.logger.error("Database configuration error: %s", error)
    return jsonify({"error": str(error)}), 503


@app.route("/")
def home() -> Any:
    return jsonify({"message": "Invoice Extraction Server Running"})


@app.get("/health")
def basic_health() -> tuple[Any, int]:
    return jsonify({"status": "ok", "service": "invoice-extraction-backend"}), 200


@app.get("/api/health")
def health() -> tuple[Any, int]:
    try:
        engine = get_engine()
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        required_tables = {
            "invoices",
            "invoice_items",
            "invoice_validations",
            "processing_jobs",
        }
        missing_tables = required_tables.difference(inspect(engine).get_table_names())
        if missing_tables:
            return jsonify(
                {
                    "status": "error",
                    "database": "connected",
                    "schema": "not_initialized",
                    "missing_tables": sorted(missing_tables),
                }
            ), 503
        return jsonify({"status": "ok", "database": "connected", "schema": "ready"}), 200
    except (RuntimeError, SQLAlchemyError) as exc:
        return jsonify({"status": "error", "database": "unavailable", "error": str(exc)}), 503


@app.route("/api/upload", methods=["POST"])
@app.route("/upload", methods=["POST"])
def upload_invoices() -> tuple[Any, int]:
    uploads = request.files.getlist("files")
    if request.files.get("file") is not None:
        uploads.append(request.files["file"])
    uploads = [upload for upload in uploads if upload and upload.filename]
    if not uploads:
        return jsonify({"error": "No files provided"}), 400
    if len(uploads) > MAX_BATCH_FILES:
        return jsonify({"error": f"A maximum of {MAX_BATCH_FILES} files can be uploaded at once"}), 400

    saved_files: list[tuple[str, str, str, int]] = []
    try:
        for upload in uploads:
            original_name, stored_name, digest, size = _save_upload(upload)
            saved_files.append((original_name, stored_name, digest, size))
    except ValueError as exc:
        for _, stored_name, _, _ in saved_files:
            (UPLOAD_FOLDER / stored_name).unlink(missing_ok=True)
        return jsonify({"error": str(exc)}), 400
    except OSError:
        for _, stored_name, _, _ in saved_files:
            (UPLOAD_FOLDER / stored_name).unlink(missing_ok=True)
        raise

    jobs: list[ProcessingJob] = []
    queue_ids: list[str] = []
    redundant_files: list[str] = []
    try:
        with database_session() as session:
            for original_name, stored_name, digest, _ in saved_files:
                existing_job = session.scalar(
                    select(ProcessingJob)
                    .where(ProcessingJob.source_sha256 == digest)
                    .with_for_update()
                )
                if existing_job is not None:
                    jobs.append(existing_job)
                    redundant_files.append(stored_name)
                    continue
                invoice = session.scalar(
                    select(Invoice).where(Invoice.file_sha256 == digest).limit(1)
                )
                job = ProcessingJob(
                    id=str(uuid.uuid4()),
                    invoice=invoice,
                    filename=original_name,
                    stored_filename=stored_name,
                    source_sha256=digest,
                    status="queued",
                )
                if invoice is not None:
                    job.status = "duplicate"
                    job.message = "This document has already been saved; no second invoice was created."
                    job.completed_at = utcnow()
                else:
                    job.message = "Invoice processing has been queued."
                    queue_ids.append(job.id)
                session.add(job)
                jobs.append(job)
    except Exception:
        for _, stored_name, _, _ in saved_files:
            (UPLOAD_FOLDER / stored_name).unlink(missing_ok=True)
        raise

    for stored_name in redundant_files:
        (UPLOAD_FOLDER / stored_name).unlink(missing_ok=True)
    for job_id in queue_ids:
        _dispatch_job(job_id)

    with database_session() as session:
        unique_jobs = list({job.id: job for job in jobs}.values())
        serialized = [_job_json(session.get(ProcessingJob, job.id)) for job in unique_jobs]
    return jsonify(
        {
            "message": "Upload saved successfully",
            "jobs": serialized,
            "job": serialized[0] if serialized else None,
            "job_id": serialized[0]["job_id"] if serialized else None,
            "filename": serialized[0]["filename"] if serialized else None,
            "processing_status": serialized[0]["status"] if serialized else None,
            "processing_message": serialized[0]["message"] if serialized else None,
        }
    ), 201


@app.get("/api/processing/<job_id>")
@app.get("/processing/<job_id>")
def get_processing_status(job_id: str) -> tuple[Any, int]:
    with database_session() as session:
        job = session.get(ProcessingJob, job_id)
        if job is None:
            return jsonify({"error": "Processing job not found"}), 404
        return jsonify(_job_json(job)), 200


@app.post("/api/processing/<job_id>/retry")
def retry_processing(job_id: str) -> tuple[Any, int]:
    with database_session() as session:
        job = _job_by_id(session, job_id)
        if job is None:
            return jsonify({"error": "Processing job not found"}), 404
        if job.status != "failed":
            return jsonify({"error": "Only failed jobs can be retried"}), 409
        active = session.scalar(
            select(ProcessingJob).where(
                ProcessingJob.source_sha256 == job.source_sha256,
                ProcessingJob.id != job.id,
                ProcessingJob.status.in_(("queued", "processing", "awaiting_callback")),
            )
        )
        if active:
            return jsonify({"error": "This invoice already has an active processing job"}), 409
        job.status = "queued"
        job.message = "Retry queued."
        job.error_code = None
        job.error_message = None
        job.process_id = None
        job.started_at = None
        job.completed_at = None
        job.updated_at = utcnow()
    _dispatch_job(job_id)
    with database_session() as session:
        return jsonify(_job_json(session.get(ProcessingJob, job_id))), 202


@app.get("/api/processing")
def list_processing_jobs() -> Any:
    limit = min(max(request.args.get("limit", 20, type=int), 1), 100)
    with database_session() as session:
        jobs = session.scalars(
            select(ProcessingJob).order_by(ProcessingJob.created_at.desc()).limit(limit)
        ).all()
        return jsonify({"jobs": [_job_json(job) for job in jobs]})


@app.post("/api/extraction/results")
@app.post("/api/automation/results")
@app.post("/invoices")
def extraction_result() -> tuple[Any, int]:
    if not _extraction_callback_secret_valid():
        if not (
            os.environ.get("AUTOMATION_SHARED_SECRET")
            or os.environ.get("EXTRACTION_CALLBACK_SECRET")
        ):
            return jsonify({"error": "Extraction callback secret is not configured"}), 503
        return jsonify({"error": "Invalid extraction callback credentials"}), 401
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Request body must be a JSON object"}), 400
    if isinstance(payload.get("invoice"), dict):
        invoice_payload = payload["invoice"]
        job_id = payload.get("job_id")
    else:
        invoice_payload = payload
        job_id = payload.get("job_id")
    if job_id is not None and not isinstance(job_id, str):
        return jsonify({"error": "job_id must be a string"}), 400

    try:
        with database_session() as session:
            job = _job_by_id(session, job_id) if job_id else None
            if job_id and job is None:
                return jsonify({"error": "Processing job not found"}), 404
            if job is None:
                workflow_filename = invoice_payload.get("file_name", "")
                if not isinstance(workflow_filename, str):
                    return jsonify({"error": "file_name must be a string"}), 400
                safe_name = secure_filename(Path(workflow_filename).name)
                job = session.scalar(
                    select(ProcessingJob)
                    .where(ProcessingJob.stored_filename == safe_name)
                    .order_by(ProcessingJob.created_at.desc())
                    .limit(1)
                    .with_for_update()
                )
            if job is None:
                return jsonify({"error": "No uploaded processing job matches this result"}), 404
            resolved_job_id = job.id
        result, status_code = _save_job_result(resolved_job_id, invoice_payload)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except LookupError:
        return jsonify({"error": "Processing job not found"}), 404
    return jsonify(result), status_code


def _list_invoice_query(session: Any) -> tuple[list[Invoice], int, int, int]:
    statement = select(Invoice)
    query = request.args.get("q", "").strip()
    if query:
        pattern = f"%{query}%"
        statement = statement.where(
            or_(Invoice.invoice_number.ilike(pattern), Invoice.vendor_name.ilike(pattern))
        )
    status = request.args.get("status", "").strip()
    if status and status.lower() not in {"all", "all statuses"}:
        if status.lower() == "processed":
            statement = statement.where(Invoice.status == "Processed")
        elif status.lower() in {"needs review", "needs_review"}:
            statement = statement.where(Invoice.status == "Needs Review")
        else:
            raise ValueError("status must be Processed or Needs Review")
    from_value = request.args.get("date_from", "")
    to_value = request.args.get("date_to", "")
    try:
        if from_value:
            statement = statement.where(Invoice.invoice_date >= date.fromisoformat(from_value))
        if to_value:
            statement = statement.where(Invoice.invoice_date <= date.fromisoformat(to_value))
    except ValueError as exc:
        raise ValueError("date_from and date_to must use YYYY-MM-DD format") from exc

    sort = request.args.get("sort", "date_desc")
    if sort == "date_asc":
        statement = statement.order_by(Invoice.invoice_date.asc(), Invoice.created_at.asc())
    elif sort == "total_asc":
        statement = statement.order_by(Invoice.total_amount.asc())
    elif sort == "total_desc":
        statement = statement.order_by(Invoice.total_amount.desc())
    else:
        statement = statement.order_by(Invoice.invoice_date.desc(), Invoice.created_at.desc())
    total = session.scalar(select(func.count()).select_from(statement.order_by(None).subquery())) or 0
    page = max(request.args.get("page", 1, type=int), 1)
    page_size = min(max(request.args.get("page_size", 100, type=int), 1), 500)
    if request.path == "/invoices" and "page" not in request.args:
        page = 1
        page_size = max(total, 1)
    invoices = session.scalars(
        statement.offset((page - 1) * page_size).limit(page_size)
    ).all()
    return invoices, total, page, page_size


@app.get("/api/invoices")
@app.get("/invoices")
def get_invoices() -> tuple[Any, int]:
    try:
        with database_session() as session:
            invoices, total, page, page_size = _list_invoice_query(session)
            response = {"invoices": [_invoice_json(invoice) for invoice in invoices]}
            if request.path == "/api/invoices":
                response.update(
                    {
                        "total": total,
                        "page": page,
                        "page_size": page_size,
                        "pages": max(1, math.ceil(total / page_size)),
                    }
                )
            return jsonify(response), 200
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@app.get("/api/invoices/export.csv")
@app.get("/invoices/export.csv")
def export_invoices_csv() -> Any:
    with database_session() as session:
        invoices = session.scalars(
            select(Invoice).order_by(Invoice.invoice_date.desc(), Invoice.created_at.desc())
        ).all()
        output = io.StringIO(newline="")
        columns = (
            "id",
            "invoice_number",
            "vendor_name",
            "customer_name",
            "invoice_date",
            "subtotal",
            "tax_amount",
            "total_amount",
            "currency",
            "status",
            "file_name",
        )
        writer = csv.DictWriter(output, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for invoice in invoices:
            row = _invoice_json(invoice)
            writer.writerow(
                {
                    **row,
                    "invoice_date": row["invoice_date"],
                    "file_name": row["file_name"],
                }
            )
        return app.response_class(
            output.getvalue(),
            mimetype="text/csv",
            headers={"Content-Disposition": "attachment; filename=invoices.csv"},
        )


@app.get("/api/invoices/<invoice_id>")
@app.get("/invoices/<invoice_id>")
def get_invoice(invoice_id: str) -> tuple[Any, int]:
    with database_session() as session:
        invoice = session.get(Invoice, invoice_id)
        if invoice is None:
            return jsonify({"error": "Invoice not found"}), 404
        return jsonify(_invoice_json(invoice)), 200


@app.route("/api/invoices/<invoice_id>", methods=["PUT", "PATCH"])
@app.route("/invoices/<invoice_id>", methods=["PUT", "PATCH"])
def update_invoice(invoice_id: str) -> tuple[Any, int]:
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Request body must be a JSON object"}), 400
    try:
        with database_session() as session:
            invoice = session.get(Invoice, invoice_id)
            if invoice is None:
                return jsonify({"error": "Invoice not found"}), 404
            updated = _normalize_invoice(payload, invoice)
            duplicate = _invoice_duplicate(
                session,
                file_sha256=updated.file_sha256,
                business_key=updated.business_key,
                excluded_id=invoice_id,
            )
            if duplicate is not None:
                raise InvoiceDuplicateConflict(
                    "Another invoice already has this invoice number and vendor"
                )
            invoice.updated_at = utcnow()
            validation = session.get(InvoiceValidation, invoice_id)
            if validation is None:
                validation = InvoiceValidation(invoice_id=invoice_id)
                session.add(validation)
            validation.missing_or_uncertain_fields = updated.validation[
                "missing_or_uncertain_fields"
            ]
            validation.amounts_consistent = updated.validation["amounts_consistent"]
            validation.item_totals_consistent = updated.validation["item_totals_consistent"]
            session.flush()
            response = _invoice_json(invoice)
        return jsonify({"message": "Invoice updated successfully", "invoice": response}), 200
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except InvoiceDuplicateConflict as exc:
        return jsonify({"error": str(exc)}), 409


@app.get("/api/invoices/<invoice_id>/file")
def get_invoice_file(invoice_id: str) -> Any:
    with database_session() as session:
        invoice = session.get(Invoice, invoice_id)
        if invoice is None:
            return jsonify({"error": "Invoice not found"}), 404
        stored_filename = invoice.stored_filename
        download_name = invoice.original_filename or stored_filename
    if not stored_filename:
        return jsonify({"error": "No uploaded document is linked to this invoice"}), 404
    return send_from_directory(
        UPLOAD_FOLDER,
        stored_filename,
        as_attachment=False,
        download_name=download_name,
    )


@app.get("/api/processing/<job_id>/file")
def get_job_file(job_id: str) -> Any:
    with database_session() as session:
        job = session.get(ProcessingJob, job_id)
        if job is None:
            return jsonify({"error": "Processing job not found"}), 404
        stored_filename = job.stored_filename
        download_name = job.filename
    return send_from_directory(
        UPLOAD_FOLDER,
        stored_filename,
        as_attachment=False,
        download_name=download_name,
    )


@app.get("/files/<filename>")
def get_uploaded_file(filename: str) -> Any:
    safe_name = secure_filename(filename)
    if not safe_name or safe_name != filename:
        return jsonify({"error": "Invalid filename"}), 400
    return send_from_directory(UPLOAD_FOLDER, safe_name, as_attachment=False)


@app.get("/api/reports")
def get_reports() -> Any:
    year = request.args.get("year", type=int) or date.today().year
    with database_session() as session:
        invoices = session.scalars(select(Invoice)).all()
        statuses: dict[str, int] = {}
        monthly: dict[int, Decimal] = {month: Decimal("0") for month in range(1, 13)}
        vendors: dict[str, dict[str, Any]] = {}
        tax_total = Decimal("0")
        total_amount = Decimal("0")
        for invoice in invoices:
            statuses[invoice.status] = statuses.get(invoice.status, 0) + 1
            if invoice.tax_amount is not None:
                tax_total += invoice.tax_amount
            if invoice.total_amount is not None:
                total_amount += invoice.total_amount
            if invoice.invoice_date and invoice.invoice_date.year == year:
                monthly[invoice.invoice_date.month] += invoice.total_amount or Decimal("0")
            vendor_name = invoice.vendor_name or "Unknown vendor"
            vendor = vendors.setdefault(
                vendor_name, {"vendor_name": vendor_name, "invoice_count": 0, "total_amount": 0.0}
            )
            vendor["invoice_count"] += 1
            vendor["total_amount"] += _as_float(invoice.total_amount) or 0.0
        return jsonify(
            {
                "year": year,
                "invoice_count": len(invoices),
                "total_amount": float(total_amount),
                "tax_total": float(tax_total),
                "status_counts": statuses,
                "monthly_totals": [
                    {"month": month, "total": float(total)}
                    for month, total in monthly.items()
                ],
                "vendors": sorted(
                    vendors.values(), key=lambda item: item["total_amount"], reverse=True
                ),
            }
        )


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG", "").lower() == "true", port=5000)
