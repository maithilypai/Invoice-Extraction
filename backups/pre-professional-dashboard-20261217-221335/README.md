# Bill and Invoice Data Extraction System

A local college prototype that uploads invoice files, processes them through UiPath, stores structured extracted data in JSON, and displays the data in a React interface.

## Architecture

```text
React frontend -> Flask API -> UiPath automation -> Flask API -> server/data.json
```

- React uploads files and displays invoice records.
- Flask stores original files in `server/uploads/` and records in `server/data.json`.
- UiPath reads new files, extracts invoice fields, validates them, and posts JSON to Flask.
- The prototype uses local files only; it does not use a database or paid OCR service.

## Existing Folders

- `server/`: Flask backend, uploaded files, and JSON storage.
- `uipath/`: UiPath documentation and intended automation location.
- `client/`: React + Vite frontend.

## Start the Backend

Open PowerShell in the project root:

```powershell
cd C:\Bill-Invoice-Extraction\server
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

The API runs at `http://127.0.0.1:5000`.

## Start the Frontend

Open a second PowerShell window:

```powershell
cd C:\Bill-Invoice-Extraction\client
npm install
npm run dev
```

Open the local URL printed by Vite.

## Upload and Processing Flow

1. Select a PDF, PNG, JPG, or JPEG in the React interface.
2. The browser sends it to `POST http://127.0.0.1:5000/upload`.
3. Flask saves it in `server/uploads/` with a collision-safe filename.
4. Start the UiPath workflow manually.
5. UiPath extracts fields and sends them to `POST http://127.0.0.1:5000/invoices`.
6. Flask preserves prior records and saves the new structured record in `server/data.json`.
7. React loads all records from `GET http://127.0.0.1:5000/invoices`.

## API Summary

- `GET /`: server status.
- `POST /upload`: upload an invoice file.
- `POST /invoices`: add an extracted invoice.
- `GET /invoices`: list all invoices.
- `GET /invoices/<id>`: get one invoice.
- `PUT /invoices/<id>` or `PATCH /invoices/<id>`: correct extracted fields.

## UiPath Status

The current Windows environment does not have `dotnet` or a discovered UiPath CLI/executable. Because this machine cannot validate a UiPath project or workflow, no fake `project.json` or `Main.xaml` has been created.

The exact prerequisite setup is documented in [`uipath/README.md`](./uipath/README.md).

## Known Limitations

- UiPath Studio and its project dependencies must be installed and licensed separately.
- OCR quality depends on the invoice layout and available local OCR engine.
- Manual review is required when fields are missing or uncertain.
- No original invoice files are deleted by the Flask upload or invoice APIs.

