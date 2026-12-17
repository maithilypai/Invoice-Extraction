# Bill and Invoice Data Extraction System

The existing React, Flask, and UiPath project stores invoice records in MySQL. The original `server/data.json` and uploaded documents are retained; the JSON file is a read-only migration source and is never overwritten by the application.

## Architecture

```text
React dashboard -> Flask /api/* -> MySQL
                             -> server/uploads/
UiPath Main.xaml -> authenticated /api/automation/results callback
```

- Flask owns invoice/job state, validations, duplicate checks, CSV export, and safe document access.
- Uploaded files remain under `server/uploads/`; invoice APIs return opaque IDs and file URLs, not server filesystem paths.
- `server/data.json` is preserved until you choose to migrate it. Matching IDs are skipped on import, and duplicate identities stop the migration.
- The existing UiPath workflow retains its PDF text/OCR extraction and diagnostic JSON output.

## Configure MySQL

Install and start a local MySQL server, create a database and application user, then set the connection string in a local environment file. Do not commit credentials.

```powershell
cd C:\Bill-Invoice-Extraction\server
Copy-Item .env.example .env
notepad .env
```

Replace `DATABASE_URL` with the actual MySQL URL:

```text
mysql+pymysql://<user>:<url-encoded-password>@127.0.0.1:3306/invoice_extraction?charset=utf8mb4
```

URL-encode reserved characters in the password and grant the application user access to the selected database. `server\.gitignore` excludes `.env`.

## Install and Migrate

```powershell
cd C:\Bill-Invoice-Extraction\server
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python migrate_json_to_mysql.py --dry-run
python migrate_json_to_mysql.py --apply
```

The dry run validates the JSON structure, IDs, duplicate identities, and MySQL connectivity without creating tables or writing data. `--apply` creates the normalized schema and imports the current JSON records in one transaction. Re-running it skips invoice IDs already present. The source JSON and uploaded PDFs are not deleted or changed. Back up your MySQL database before a production migration.

The schema includes `invoices`, `invoice_items`, `invoice_validations`, and `processing_jobs`. MySQL is required for application use; SQLite is permitted only by isolated backend tests.

## Start the Application

Backend PowerShell:

```powershell
cd C:\Bill-Invoice-Extraction\server
.\venv\Scripts\Activate.ps1
python app.py
```

Frontend in a second PowerShell window:

```powershell
cd C:\Bill-Invoice-Extraction\client
npm install
npm run dev
```

Open the localhost URL printed by Vite. Flask listens at `http://127.0.0.1:5000`; its database readiness endpoint is `http://127.0.0.1:5000/api/health`.

## UiPath Runtime Requirement

Uploads create persistent jobs and are handed to the background processor. This computer does not have a supported UiPath Robot/CLI execution component or configured Orchestrator connection, so a job is accurately marked **Failed** rather than pretending extraction ran. An invoice is not marked **Processed** or inserted into MySQL until an authenticated workflow result has passed validation and been committed.

The existing `uipath\Solution\InvoiceExtraction\project.json` declares a Windows workflow targeting `net10.0` and Studio version `27.0.208.0`. Install a UiPath Robot/Studio release that UiPath documents as compatible with that target, and configure a supported unattended Robot/Orchestrator execution connection for this process. That service must pass the uploaded PDF, Flask API base URL, job ID, and output JSON configuration to the workflow. Set the same strong `AUTOMATION_SHARED_SECRET` for Flask and the Robot process so the callback can authenticate. Confirm the runtime’s official execution interface before enabling a runner; the application does not guess CLI syntax or accept executable paths from API requests.

The environment check found no `UiRobot.exe`, `uipcli`, `UiPath.Studio.exe`, or `dotnet` on `PATH`, and no Orchestrator connection is configured. Automatic UiPath extraction, the workflow build, and OCR cannot be verified on this computer until those prerequisites are installed. The existing workflow currently extracts PDFs only; images can be uploaded but will receive a **Failed** status for unsupported extraction.

## API

- `GET /api/health`: MySQL readiness.
- `POST /api/upload` (`files`, or legacy single `file`): upload up to 10 files, 25 MB each.
- `GET /api/processing?limit=20`, `GET /api/processing/<job_id>`: persistent job state.
- `POST /api/processing/<job_id>/retry`: retry a failed PDF job.
- `POST /api/automation/results`: authenticated UiPath callback.
- `GET /api/invoices`: paged invoice list; supports `q`, `status`, `date_from`, `date_to`, `sort`, `page`, and `page_size`.
- `GET /api/invoices/<id>` and `PUT`/`PATCH /api/invoices/<id>`: read and correct invoices.
- `GET /api/invoices/<id>/file`: safely serve the linked original document.
- `GET /api/invoices/export.csv`, `GET /api/reports`: CSV and aggregate reports.

Legacy read/upload/update paths remain available. The old invoice POST callback path requires the same automation secret.

## Tests

```powershell
cd C:\Bill-Invoice-Extraction\server
.\venv\Scripts\python.exe -m unittest discover -s tests -v
.\venv\Scripts\python.exe -m py_compile app.py models.py database.py migrate_json_to_mysql.py

cd C:\Bill-Invoice-Extraction\client
npm run lint
npm run build
```

Backend tests use a temporary SQLite database and temporary upload folder. They do not modify `server/data.json`, the saved invoice, or existing uploaded documents. A real MySQL server is required to validate the migration and MySQL-specific runtime behavior.
