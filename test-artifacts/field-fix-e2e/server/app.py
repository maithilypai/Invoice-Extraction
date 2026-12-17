
from flask import Flask, jsonify, request
from flask_cors import CORS
import json
import os
import threading
import uuid
from datetime import datetime, timezone
from werkzeug.utils import secure_filename

app = Flask(__name__)
CORS(app)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
DATA_FILE = os.path.join(BASE_DIR, "data.json")
ALLOWED_EXTENSIONS = {"pdf", "png", "jpg", "jpeg"}
DATA_LOCK = threading.Lock()

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 25 * 1024 * 1024

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

def load_invoices():
    if not os.path.exists(DATA_FILE):
        return []
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as file:
            data = json.load(file)
        if not isinstance(data, dict) or not isinstance(data.get("invoices", []), list):
            raise ValueError("data.json must contain an 'invoices' list")
        return data["invoices"]
    except (json.JSONDecodeError, OSError, ValueError) as exc:
        backup_path = DATA_FILE + ".invalid-" + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        try:
            if os.path.exists(DATA_FILE):
                os.replace(DATA_FILE, backup_path)
        except OSError:
            pass
        app.logger.error("Could not read %s safely: %s", DATA_FILE, exc)
        return []

def save_invoices(invoices):
    temp_path = DATA_FILE + ".tmp"
    with open(temp_path, "w", encoding="utf-8") as file:
        json.dump({"invoices": invoices}, file, indent=2, ensure_ascii=False)
        file.flush()
        os.fsync(file.fileno())
    os.replace(temp_path, DATA_FILE)

def unique_filename(filename):
    safe_name = secure_filename(filename)
    if not safe_name:
        return None
    if not os.path.exists(os.path.join(UPLOAD_FOLDER, safe_name)):
        return safe_name
    stem, extension = os.path.splitext(safe_name)
    return f"{stem}-{uuid.uuid4().hex[:8]}{extension}"

def normalize_invoice(payload, existing=None):
    existing = existing or {}
    record = dict(existing)
    record.update(payload)
    record["id"] = record.get("id") or str(uuid.uuid4())
    record.setdefault("invoice_number", "")
    record.setdefault("invoice_date", "")
    record.setdefault("vendor_name", "")
    record.setdefault("items", [])
    record.setdefault("subtotal", None)
    record.setdefault("tax_amount", None)
    record.setdefault("total_amount", None)
    record.setdefault("file_name", "")
    record.setdefault("file_path", "")
    record.setdefault("raw_ocr_text", "")
    record.setdefault("status", "Processed")
    record.setdefault("needs_review", False)

    for key in ("invoice_number", "invoice_date", "vendor_name", "file_name", "file_path", "raw_ocr_text", "status"):
        if record.get(key) is None:
            record[key] = ""
    if not isinstance(record["items"], list):
        record["items"] = []
    for item in record["items"]:
        if not isinstance(item, dict):
            continue
        item.setdefault("item_name", "")
        item.setdefault("quantity", None)
        item.setdefault("unit_price", None)
        item.setdefault("amount", None)
        if item["item_name"] is None:
            item["item_name"] = ""
    record["needs_review"] = bool(record.get("needs_review"))
    return record

def validate_invoice_payload(payload):
    if not isinstance(payload, dict):
        return "Request body must be a JSON object"
    if "items" in payload and not isinstance(payload["items"], list):
        return "items must be a list"
    for item in payload.get("items", []):
        if not isinstance(item, dict):
            return "Each item must be a JSON object"
    return None

def find_invoice(invoices, invoice_id):
    return next((record for record in invoices if record.get("id") == invoice_id), None)

@app.route("/")
def home():
    return jsonify({"message": "Invoice Extraction Server Running"})

@app.route("/upload", methods=["POST"])
def upload_invoice():
    if "file" not in request.files:
        return jsonify({"error": "No file provided"}), 400

    file = request.files["file"]

    if file.filename == "":
        return jsonify({"error": "No file selected"}), 400

    if not allowed_file(file.filename):
        return jsonify({"error": "Invalid file format"}), 400

    filename = unique_filename(file.filename)
    if filename is None:
        return jsonify({"error": "Invalid file name"}), 400

    file_path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
    file.save(file_path)

    return jsonify({
        "message": "Invoice uploaded successfully",
        "filename": filename,
        "file_path": file_path
    }), 200

@app.route("/invoices", methods=["POST"])
def create_invoice():
    payload = request.get_json(silent=True)
    error = validate_invoice_payload(payload)
    if error:
        return jsonify({"error": error}), 400

    with DATA_LOCK:
        invoices = load_invoices()
        record = normalize_invoice(payload)

        file_name = record.get("file_name")
        if file_name:
            existing = next(
                (invoice for invoice in invoices if invoice.get("file_name") == file_name),
                None,
            )
            if existing is not None:
                return jsonify({
                    "message": "Invoice already processed",
                    "invoice": existing,
                }), 200

        required_values = (
            record["invoice_number"],
            record["invoice_date"],
            record["vendor_name"],
            record["total_amount"],
        )
        if any(value in ("", None) for value in required_values):
            record["needs_review"] = True
            record["status"] = "Needs Review"
        else:
            record["needs_review"] = bool(record["needs_review"])
            if record["needs_review"]:
                record["status"] = "Needs Review"
            else:
                record["status"] = "Processed"

        invoices.append(record)
        save_invoices(invoices)

    return jsonify({"message": "Invoice saved successfully", "invoice": record}), 201

@app.route("/invoices", methods=["GET"])
def get_invoices():
    with DATA_LOCK:
        invoices = load_invoices()
    return jsonify({"invoices": invoices}), 200

@app.route("/invoices/<invoice_id>", methods=["GET"])
def get_invoice(invoice_id):
    with DATA_LOCK:
        invoices = load_invoices()
    record = find_invoice(invoices, invoice_id)
    if record is None:
        return jsonify({"error": "Invoice not found"}), 404
    return jsonify(record), 200

@app.route("/invoices/<invoice_id>", methods=["PUT", "PATCH"])
def update_invoice(invoice_id):
    payload = request.get_json(silent=True)
    error = validate_invoice_payload(payload)
    if error:
        return jsonify({"error": error}), 400

    with DATA_LOCK:
        invoices = load_invoices()
        record = find_invoice(invoices, invoice_id)
        if record is None:
            return jsonify({"error": "Invoice not found"}), 404

        updated = normalize_invoice(payload, record)
        updated["id"] = invoice_id
        if updated["needs_review"]:
            updated["status"] = "Needs Review"
        elif updated["status"] == "Needs Review":
            updated["status"] = "Processed"

        for index, existing in enumerate(invoices):
            if existing.get("id") == invoice_id:
                invoices[index] = updated
                break
        save_invoices(invoices)

    return jsonify({"message": "Invoice updated successfully", "invoice": updated}), 200

if __name__ == "__main__":
    app.run(debug=False, port=5003)
