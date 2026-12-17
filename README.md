# Bill and Invoice Data Extraction System

The existing React and Flask application processes invoice PDFs and images locally with Python. Flask stores invoice data and persistent processing jobs in the configured MySQL database. The legacy `server/data.json` and existing uploaded documents are retained; application processing does not overwrite or delete them.

## Architecture

```text
React dashboard -> Flask upload and job API -> Python background queue
                                              -> PyMuPDF text extraction
                                              -> Tesseract OCR fallback
                                              -> Pillow image handling
                                              -> SQLAlchemy / MySQL
```

- PDF text is extracted directly when available; scanned PDF pages and uploaded PNG/JPG/JPEG images use Tesseract OCR.
- Invoice fields and line items are validated before the result is stored. Missing or inconsistent information is saved as **Needs Review**; missing values are not fabricated.
- Uploaded files remain in `server/uploads/`. The JSON migration source remains unchanged.
- The legacy `uipath/` project files are retained as project assets but are not part of the active upload or extraction path.

## Configure MySQL

Install and start MySQL, create a database and application user, then configure the connection in `server/.env`. Do not commit database credentials.

```powershell
cd C:\Bill-Invoice-Extraction\server
Copy-Item .env.example .env
notepad .env
```

Set `DATABASE_URL` to the actual MySQL connection string:

```text
mysql+pymysql://<user>:<url-encoded-password>@127.0.0.1:3306/invoice_extraction?charset=utf8mb4
```

URL-encode reserved characters in the password. `server\.gitignore` excludes `.env`.
For Aiven, place its CA certificate at `server\ca.pem`; the Flask engine passes it to PyMySQL and verifies the server certificate and hostname. The same file is present in the Docker image, while credentials remain environment variables.

## Install Python and OCR Dependencies

Install Tesseract OCR 5 or later. On Windows, the default executable location is `C:\Program Files\Tesseract-OCR\tesseract.exe`. Set `TESSERACT_CMD` in `.env` if it is installed elsewhere. The Python virtual environment installs PyMuPDF, pytesseract, and Pillow from the requirements file:

```powershell
cd C:\Bill-Invoice-Extraction\server
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## Migrate Existing JSON Records (Optional)

```powershell
cd C:\Bill-Invoice-Extraction\server
.\venv\Scripts\python.exe migrate_json_to_mysql.py --dry-run
.\venv\Scripts\python.exe migrate_json_to_mysql.py --apply
```

The dry run validates records and MySQL connectivity without writing data. Applying creates the existing normalized schema and imports records transactionally. Existing IDs are skipped; duplicate invoice identities stop the migration. `server/data.json` and uploaded source files are not changed. Back up MySQL before a production migration.

## Run the Application

Start Flask in one PowerShell window:

```powershell
cd C:\Bill-Invoice-Extraction\server
.\venv\Scripts\Activate.ps1
python app.py
```

Start React in a second PowerShell window:

```powershell
cd C:\Bill-Invoice-Extraction\client
npm install
npm run dev
```

Open the localhost URL printed by Vite. Flask listens at `http://127.0.0.1:5000`; check database readiness at `http://127.0.0.1:5000/api/health`.

## Render Docker Deployment

The backend Dockerfile installs Tesseract with English language data and starts Flask through Gunicorn on Render's `$PORT`. The Docker build context is `server`; `.dockerignore` excludes `.env`, uploads, JSON invoice data, local virtual environments, and private key files while including `ca.pem`.

To build and run locally with Docker:

```powershell
docker build -t invoice-extraction .\server
docker run --rm -p 10000:10000 --env-file .\server\.env invoice-extraction
```

On Render, create a Docker web service with `server` as its root directory. Set `DATABASE_URL` to the Aiven MySQL URL (the backend accepts `mysql://` and converts it to the PyMySQL driver) and set `CORS_ORIGINS` to the exact public Vercel origin, for example `https://your-project.vercel.app`. Add each custom or preview origin explicitly; do not use `*`. Render supplies the listening `PORT`; the image sets `TESSERACT_CMD=/usr/bin/tesseract` and includes `ca.pem` for verified Aiven TLS. In Vercel, set `VITE_API_BASE_URL=https://invoice-extraction-backend-ak7x.onrender.com/api` and redeploy after changing it. Do not upload `.env` or database credentials as image files. The container filesystem is ephemeral; configure a persistent Render disk at `/app/uploads` if uploaded source documents must survive restarts and deployments.

## API

- `GET /api/health`: MySQL and schema readiness.
- `POST /api/upload` (`files`, or legacy single `file`): upload up to 10 PDF or image files, 25 MB each; processing is queued automatically.
- `GET /api/processing?limit=20`, `GET /api/processing/<job_id>`: processing status.
- `POST /api/processing/<job_id>/retry`: retry a failed extraction.
- `GET /api/invoices`: paged invoice list; supports search, status/date filters, sorting, and pagination.
- `GET /api/invoices/<id>` and `PUT`/`PATCH /api/invoices/<id>`: read and correct invoices.
- `GET /api/invoices/<id>/file`: safely serve the original document.
- `GET /api/invoices/export.csv`, `GET /api/reports`: CSV export and aggregate reports.
- `POST /api/extraction/results`: optional authenticated extraction callback. Configure the existing `AUTOMATION_SHARED_SECRET` to enable it. The old callback endpoint/header remains supported, and `EXTRACTION_CALLBACK_SECRET` is accepted as an alias; the local Python worker does not need callback authentication.

## Tests

```powershell
cd C:\Bill-Invoice-Extraction\server
.\venv\Scripts\python.exe -m unittest discover -s tests -v
.\venv\Scripts\python.exe -m py_compile app.py extractor.py models.py database.py migrate_json_to_mysql.py

cd C:\Bill-Invoice-Extraction\client
npm run lint
npm run build
```

Backend tests use temporary SQLite data and upload folders, and OCR regression tests use generated files. They do not modify `server/data.json` or existing uploads. A live MySQL server is required to verify MySQL-specific runtime behavior.
