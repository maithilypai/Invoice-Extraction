import csv
import io
import json
import math
import os
import threading
import uuid
from copy import deepcopy
from datetime import datetime, timezone

from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
from werkzeug.utils import secure_filename

app = Flask(__name__)
CORS(app)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
DATA_FILE = os.path.join(BASE_DIR, "data.json")
ALLOWED_EXTENSIONS = {"pdf", "png", "jpg", "jpeg"}
MAX_UPLOAD_BYTES = 25 * 1024 * 1024
DATA_LOCK = threading.RLock()
PROCESSING_LOCK = threading.Lock()
PROCESSING_JOBS = {}

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_BYTES

MANAGED_REVIEW_REASONS = {
    "invoice_number",
    "invoice_date",
    "invoice_date_uncertain",
    "vendor_name",
    "subtotal",
    "tax_amount",
    "total_amount",
    "items",
    "amounts_consistency",
    "item_totals_consistency",
    "manual_review",
}


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def load_invoices():
    if not os.path.exists(DATA_FILE):
        return []
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as file:
            data = json.load(file)
    except (json.JSONDecodeError, OSError) as exc:
        app.logger.exception("Could not read invoice storage")
        raise RuntimeError("Invoice storage could not be read; existing data was left untouched") from exc

    if not isinstance(data, dict) or not isinstance(data.get("invoices"), list):
        raise RuntimeError("Invoice storage has an invalid format; existing data was left untouched")
    if any(not isinstance(invoice, dict) for invoice in data["invoices"]):
        raise RuntimeError("Invoice storage contains an invalid record; existing data was left untouched")
    return data["invoices"]


def save_invoices(invoices):
    temp_path = DATA_FILE + "." + uuid.uuid4().hex + ".tmp"
    try:
        with open(temp_path, "w", encoding="utf-8") as file:
            json.dump({"invoices": invoices}, file, indent=2, ensure_ascii=False, allow_nan=False)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temp_path, DATA_FILE)
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)


def safe_number(value, field_name):
    if value in (None, ""):
        return None
    if isinstance(value, bool):
        raise ValueError(f"{field_name} must be a number or null")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field_name} must be a number or null") from exc
    if not math.isfinite(number):
        raise ValueError(f"{field_name} must be a finite number")
    return number


def is_valid_invoice_date(value):
    if not value:
        return False
    formats = (
        "%Y-%m-%d",
        "%d-%m-%Y",
        "%d/%m/%Y",
        "%m/%d/%Y",
        "%d-%m-%y",
        "%d/%m/%y",
        "%d %b %Y",
        "%d %B %Y",
        "%B %d, %Y",
        "%b %d, %Y",
    )
    return any(_date_matches(value, date_format) for date_format in formats)


def _date_matches(value, date_format):
    try:
        datetime.strptime(value.strip(), date_format)
        return True
    except ValueError:
        return False


def normalize_invoice(payload, existing=None):
    record = deepcopy(existing or {})
    record.update(payload)
    record["id"] = (existing or {}).get("id") or str(uuid.uuid4())

    text_fields = (
        "invoice_number",
        "invoice_date",
        "vendor_name",
        "customer_name",
        "file_name",
        "file_path",
        "raw_ocr_text",
        "extraction_method",
    )
    for field in text_fields:
        value = record.get(field)
        if value is None:
            record[field] = ""
        elif not isinstance(value, str):
            raise ValueError(f"{field} must be a string")

    numeric_fields = ("subtotal", "tax_amount", "total_amount")
    for field in numeric_fields:
        record[field] = safe_number(record.get(field), field)

    raw_items = record.get("items", [])
    if not isinstance(raw_items, list):
        raise ValueError("items must be a list")
    items = []
    for index, item in enumerate(raw_items):
        if not isinstance(item, dict):
            raise ValueError(f"items[{index}] must be an object")
        normalized_item = deepcopy(item)
        item_name = normalized_item.get("item_name", "")
        if item_name is None:
            item_name = ""
        if not isinstance(item_name, str):
            raise ValueError(f"items[{index}].item_name must be a string")
        normalized_item["item_name"] = item_name
        for field in ("quantity", "unit_price", "amount"):
            normalized_item[field] = safe_number(
                normalized_item.get(field), f"items[{index}].{field}"
            )
        items.append(normalized_item)
    record["items"] = items

    existing_reasons = record.get("review_reasons", [])
    if not isinstance(existing_reasons, list):
        existing_reasons = []
    reasons = [
        reason
        for reason in existing_reasons
        if isinstance(reason, str) and reason not in MANAGED_REVIEW_REASONS
    ]
    requested_review = record.get("needs_review", False)
    if not isinstance(requested_review, bool):
        raise ValueError("needs_review must be a boolean")
    for field in ("invoice_number", "invoice_date", "vendor_name", "total_amount"):
        if record.get(field) in ("", None):
            reasons.append(field)
    if not is_valid_invoice_date(record.get("invoice_date", "")) and record.get("invoice_date"):
        reasons.append("invoice_date_uncertain")
    if not items:
        reasons.append("items")
    if record.get("subtotal") is None:
        reasons.append("subtotal")
    if record.get("tax_amount") is None:
        reasons.append("tax_amount")
    if record.get("total_amount") is None:
        reasons.append("total_amount")

    amounts_consistent = None
    if all(record.get(field) is not None for field in ("subtotal", "tax_amount", "total_amount")):
        amounts_consistent = abs(
            record["subtotal"] + record["tax_amount"] - record["total_amount"]
        ) <= 0.02
        if not amounts_consistent:
            reasons.append("amounts_consistency")

    item_amounts = [item["amount"] for item in items]
    item_totals_consistent = None
    if record.get("subtotal") is not None and item_amounts and all(
        amount is not None for amount in item_amounts
    ):
        item_totals_consistent = abs(sum(item_amounts) - record["subtotal"]) <= 0.02
        if not item_totals_consistent:
            reasons.append("item_totals_consistency")

    if requested_review and not reasons:
        reasons.append("manual_review")
    reasons = list(dict.fromkeys(reasons))
    needs_review = bool(reasons)
    record["review_reasons"] = reasons
    record["validation"] = {
        "missing_or_uncertain_fields": reasons,
        "amounts_consistent": amounts_consistent,
        "item_totals_consistent": item_totals_consistent,
    }
    record["needs_review"] = needs_review
    record["status"] = "Needs Review" if needs_review else "Processed"
    return record


def validate_invoice_payload(payload):
    if not isinstance(payload, dict):
        return "Request body must be a JSON object"
    return None


def invoice_duplicate(invoices, record, excluded_id=None):
    file_name = record.get("file_name", "").casefold()
    invoice_number = record.get("invoice_number", "").strip().casefold()
    vendor_name = record.get("vendor_name", "").strip().casefold()
    for invoice in invoices:
        if invoice.get("id") == excluded_id:
            continue
        if file_name and (invoice.get("file_name") or "").casefold() == file_name:
            return invoice
        if (
            invoice_number
            and vendor_name
            and (invoice.get("invoice_number") or "").strip().casefold() == invoice_number
            and (invoice.get("vendor_name") or "").strip().casefold() == vendor_name
        ):
            return invoice
    return None


def update_processing_jobs(file_name, status, message, invoice=None):
    with PROCESSING_LOCK:
        for job in PROCESSING_JOBS.values():
            if job["filename"].casefold() == file_name.casefold():
                job["status"] = status
                job["message"] = message
                job["invoice"] = invoice
                job["updated_at"] = datetime.now(timezone.utc).isoformat()


def file_signature_matches(extension, stream):
    position = stream.tell()
    header = stream.read(8)
    stream.seek(position)
    if extension == "pdf":
        return header.startswith(b"%PDF-")
    if extension == "png":
        return header.startswith(b"\x89PNG\r\n\x1a\n")
    if extension in {"jpg", "jpeg"}:
        return header.startswith(b"\xff\xd8\xff")
    return False


def save_uploaded_file(upload):
    safe_name = secure_filename(upload.filename or "")
    if not safe_name or not allowed_file(safe_name):
        raise ValueError("Unsupported or invalid filename")
    extension = safe_name.rsplit(".", 1)[1].lower()
    if not file_signature_matches(extension, upload.stream):
        raise ValueError("File contents do not match the selected PDF or image format")

    stem, suffix = os.path.splitext(safe_name)
    stem = stem[:120]
    for _ in range(5):
        stored_name = f"{stem}-{uuid.uuid4().hex[:8]}{suffix.lower()}"
        destination = os.path.join(UPLOAD_FOLDER, stored_name)
        try:
            descriptor = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            continue
        try:
            with os.fdopen(descriptor, "wb") as target:
                upload.save(target)
        except Exception:
            if os.path.exists(destination):
                os.remove(destination)
            raise
        return stored_name, destination
    raise OSError("Could not allocate a unique upload filename")


@app.errorhandler(413)
def request_too_large(_error):
    return jsonify({"error": f"File exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MB upload limit"}), 413


@app.errorhandler(RuntimeError)
def storage_error(error):
    return jsonify({"error": str(error)}), 500


@app.errorhandler(OSError)
def file_error(error):
    app.logger.exception("File operation failed")
    return jsonify({"error": "A local file operation failed"}), 500


@app.route("/")
def home():
    return jsonify({"message": "Invoice Extraction Server Running"})


@app.route("/upload", methods=["POST"])
def upload_invoice():
    if "file" not in request.files:
        return jsonify({"error": "No file provided"}), 400
    upload = request.files["file"]
    if not upload.filename:
        return jsonify({"error": "No file selected"}), 400
    if not allowed_file(upload.filename):
        return jsonify({"error": "Unsupported file type. Upload PDF, PNG, JPG, or JPEG"}), 400

    try:
        filename, file_path = save_uploaded_file(upload)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    job_id = str(uuid.uuid4())
    job = {
        "job_id": job_id,
        "filename": filename,
        "file_path": file_path,
        "status": "awaiting_manual_uipath",
        "message": "Upload saved. Run the existing UiPath workflow with this file to extract invoice details.",
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "invoice": None,
    }
    with PROCESSING_LOCK:
        PROCESSING_JOBS[job_id] = job

    return jsonify({
        "message": "Invoice uploaded successfully",
        "filename": filename,
        "file_path": file_path,
        "job_id": job_id,
        "processing_status": job["status"],
        "processing_message": job["message"],
    }), 201


@app.route("/processing/<job_id>", methods=["GET"])
def get_processing_status(job_id):
    with PROCESSING_LOCK:
        job = PROCESSING_JOBS.get(job_id)
        if job is None:
            return jsonify({"error": "Processing job not found. The server may have restarted."}), 404
        return jsonify(deepcopy(job)), 200


@app.route("/invoices", methods=["POST"])
def create_invoice():
    payload = request.get_json(silent=True)
    error = validate_invoice_payload(payload)
    if error:
        return jsonify({"error": error}), 400

    try:
        with DATA_LOCK:
            invoices = load_invoices()
            record = normalize_invoice(payload)
            duplicate = invoice_duplicate(invoices, record)
            if duplicate is not None:
                if record.get("file_name"):
                    update_processing_jobs(
                        record["file_name"],
                        "duplicate",
                        "This invoice already exists; the existing record was kept.",
                        duplicate,
                    )
                return jsonify({
                    "message": "Duplicate invoice; existing record was kept",
                    "invoice": duplicate,
                    "duplicate": True,
                }), 200
            invoices.append(record)
            save_invoices(invoices)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    if record.get("file_name"):
        update_processing_jobs(
            record["file_name"],
            "needs_review" if record["needs_review"] else "processed",
            "Extraction saved. Review fields flagged as missing or inconsistent."
            if record["needs_review"]
            else "Invoice extracted and saved successfully.",
            record,
        )
    return jsonify({"message": "Invoice saved successfully", "invoice": record}), 201


@app.route("/invoices", methods=["GET"])
def get_invoices():
    with DATA_LOCK:
        invoices = load_invoices()
    return jsonify({"invoices": invoices}), 200


@app.route("/invoices/export.csv", methods=["GET"])
def export_invoices_csv():
    with DATA_LOCK:
        invoices = load_invoices()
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
        "status",
        "file_name",
    )
    writer = csv.DictWriter(output, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    for invoice in invoices:
        writer.writerow(invoice)
    return app.response_class(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=invoices.csv"},
    )


@app.route("/invoices/<invoice_id>", methods=["GET"])
def get_invoice(invoice_id):
    with DATA_LOCK:
        record = next((item for item in load_invoices() if item.get("id") == invoice_id), None)
    if record is None:
        return jsonify({"error": "Invoice not found"}), 404
    return jsonify(record), 200


@app.route("/invoices/<invoice_id>", methods=["PUT", "PATCH"])
def update_invoice(invoice_id):
    payload = request.get_json(silent=True)
    error = validate_invoice_payload(payload)
    if error:
        return jsonify({"error": error}), 400
    try:
        with DATA_LOCK:
            invoices = load_invoices()
            index = next(
                (position for position, item in enumerate(invoices) if item.get("id") == invoice_id),
                None,
            )
            if index is None:
                return jsonify({"error": "Invoice not found"}), 404
            existing = invoices[index]
            updated = normalize_invoice(payload, existing)
            updated["id"] = invoice_id
            updated["file_name"] = existing.get("file_name", "")
            updated["file_path"] = existing.get("file_path", "")
            duplicate = invoice_duplicate(invoices, updated, excluded_id=invoice_id)
            if duplicate is not None:
                return jsonify({"error": "Another invoice already has this invoice number and vendor"}), 409
            invoices[index] = updated
            save_invoices(invoices)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    return jsonify({"message": "Invoice updated successfully", "invoice": updated}), 200


@app.route("/files/<filename>", methods=["GET"])
def get_uploaded_file(filename):
    safe_name = secure_filename(filename)
    if not safe_name or safe_name != filename:
        return jsonify({"error": "Invalid filename"}), 400
    return send_from_directory(UPLOAD_FOLDER, safe_name, as_attachment=False)


if __name__ == "__main__":
    app.run(debug=True, port=5000)
