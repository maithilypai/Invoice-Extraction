import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

from sqlalchemy import inspect, select

from app import DATA_FILE, UPLOAD_FOLDER, _normalize_invoice
from database import get_engine, new_session
from models import Base, Invoice, InvoiceValidation


def load_source(path: Path) -> list[dict[str, Any]]:
    try:
        with path.open("r", encoding="utf-8") as source_file:
            data = json.load(source_file)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not read the JSON migration source: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("invoices"), list):
        raise ValueError("The JSON source must contain an 'invoices' array")
    if any(not isinstance(invoice, dict) for invoice in data["invoices"]):
        raise ValueError("The JSON source contains a non-object invoice record")
    return data["invoices"]


def contained_upload(source: dict[str, Any]) -> tuple[str, str | None]:
    original_name = Path(str(source.get("file_name") or "")).name
    supplied_path = source.get("file_path")
    candidates = []
    if isinstance(supplied_path, str) and supplied_path:
        candidates.append(Path(supplied_path))
    if original_name:
        candidates.append(UPLOAD_FOLDER / original_name)
    for candidate in candidates:
        try:
            resolved = candidate.resolve(strict=True)
            resolved.relative_to(UPLOAD_FOLDER.resolve())
        except (OSError, ValueError):
            continue
        if not resolved.is_file():
            continue
        digest = hashlib.sha256()
        with resolved.open("rb") as uploaded_file:
            for chunk in iter(lambda: uploaded_file.read(1024 * 1024), b""):
                digest.update(chunk)
        return original_name or resolved.name, digest.hexdigest()
    return original_name, None


def prepare_records(source_records: list[dict[str, Any]]) -> list[Invoice]:
    prepared: list[Invoice] = []
    seen_ids: set[str] = set()
    seen_file_hashes: set[str] = set()
    seen_business_keys: set[str] = set()
    for index, source in enumerate(source_records):
        identifier = source.get("id")
        if identifier is None:
            raise ValueError(f"Invoice at index {index} is missing its existing id")
        if not isinstance(identifier, str) or not identifier.strip():
            raise ValueError(f"Invoice at index {index} has an invalid id")
        if identifier in seen_ids:
            raise ValueError(f"The JSON source contains duplicate invoice id {identifier}")
        seen_ids.add(identifier)

        filename, file_hash = contained_upload(source)
        invoice = _normalize_invoice(
            source,
            stored_filename=Path(str(source.get("file_path") or filename)).name
            if file_hash
            else "",
            original_filename=filename,
            file_sha256=file_hash,
        )
        invoice.id = identifier
        if invoice.file_sha256 and invoice.file_sha256 in seen_file_hashes:
            raise ValueError(f"The JSON source has duplicate uploaded content for invoice {identifier}")
        if invoice.business_key and invoice.business_key in seen_business_keys:
            raise ValueError(f"The JSON source has duplicate invoice identity for invoice {identifier}")
        if invoice.file_sha256:
            seen_file_hashes.add(invoice.file_sha256)
        if invoice.business_key:
            seen_business_keys.add(invoice.business_key)
        prepared.append(invoice)
    return prepared


def migrate(records: list[Invoice], *, dry_run: bool) -> tuple[int, int]:
    engine = get_engine()
    with engine.connect() as connection:
        connection.exec_driver_sql("SELECT 1")
    if dry_run:
        return len(records), 0

    Base.metadata.create_all(engine)
    session = new_session()
    inserted = 0
    skipped = 0
    try:
        with session.begin():
            for record in records:
                existing_id = session.get(Invoice, record.id)
                if existing_id is not None:
                    skipped += 1
                    continue
                if record.file_sha256:
                    duplicate_file = session.scalar(
                        select(Invoice.id).where(Invoice.file_sha256 == record.file_sha256)
                    )
                    if duplicate_file:
                        raise ValueError(
                            f"Uploaded document for invoice {record.id} already exists as {duplicate_file}"
                        )
                if record.business_key:
                    duplicate_business = session.scalar(
                        select(Invoice.id).where(Invoice.business_key == record.business_key)
                    )
                    if duplicate_business:
                        raise ValueError(
                            f"Invoice identity for {record.id} already exists as {duplicate_business}"
                        )
                session.add(record)
                session.flush()
                session.add(
                    InvoiceValidation(
                        invoice_id=record.id,
                        missing_or_uncertain_fields=record.validation[
                            "missing_or_uncertain_fields"
                        ],
                        amounts_consistent=record.validation["amounts_consistent"],
                        item_totals_consistent=record.validation["item_totals_consistent"],
                    )
                )
                inserted += 1
    finally:
        session.close()
    return inserted, skipped


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Migrate existing server/data.json invoices into configured MySQL."
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true", help="Validate and count without writing")
    mode.add_argument("--apply", action="store_true", help="Create the schema and migrate records")
    args = parser.parse_args()

    try:
        source_records = load_source(DATA_FILE)
        records = prepare_records(source_records)
        inspected, skipped = migrate(records, dry_run=args.dry_run)
    except (RuntimeError, ValueError, OSError) as exc:
        print(f"Migration stopped: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"Migration failed; review MySQL connectivity and schema: {exc}", file=sys.stderr)
        return 1

    if args.dry_run:
        print(f"Dry run passed: {inspected} JSON invoice(s) validated; no records were written.")
    else:
        print(
            f"Migration completed: {inspected} invoice(s) inserted; "
            f"{skipped} existing IDs skipped. server/data.json was not modified."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
