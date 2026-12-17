# UiPath Invoice Extraction

## Existing Project

The existing UiPath solution is preserved at:

```text
uipath\Solution\InvoiceExtraction\
  project.json
  Main.xaml
  run-arguments.json
  output\invoice-results.json
```

`Main.xaml` accepts `in_InputFolder`, `in_PdfFilePath`, `in_ApiBaseUrl`, and `in_OutputJsonFile`. It reads native PDF text, uses the configured UiPath Document OCR activity when the text is empty, extracts invoice fields and item rows, validates totals, checks for existing records, posts to Flask, logs per-file failures, and writes diagnostic JSON.

## Run Manually

1. Start Flask from PowerShell:

   ```powershell
   cd C:\Bill-Invoice-Extraction\server
   .\venv\Scripts\Activate.ps1
   python app.py
   ```

2. In UiPath Studio, open `C:\Bill-Invoice-Extraction\uipath\Solution\InvoiceExtraction`.
3. Set `in_InputFolder` to `C:\Bill-Invoice-Extraction\server\uploads`.
4. Set `in_PdfFilePath` to the full path of a single uploaded PDF. Leave it empty to process PDFs in the folder.
5. Set `in_ApiBaseUrl` to `http://127.0.0.1:5000`.
6. Keep `in_OutputJsonFile` at `C:\Bill-Invoice-Extraction\uipath\Solution\InvoiceExtraction\output\invoice-results.json`.
7. Run `Main.xaml`; verify saved records at `http://127.0.0.1:5000/invoices`.

For folder processing, the workflow currently filters for PDFs. The Flask uploader also accepts PNG/JPG/JPEG, but image-file OCR through this existing workflow has not been validated; use PDF files for the current UiPath integration.

## Automatic Execution Availability

Automatic launching is intentionally disabled in this environment. Checks found no `dotnet`, `uipcli`, `UiRobot.exe`, or `UiPath.Studio.exe` command or installation in the common Windows install locations. Existing UiPath project/build artifacts are present, but they do not prove that a runnable Robot is installed.

The React application therefore reports `Awaiting UiPath` after upload and polls Flask for the result. Run the existing workflow manually in Studio; no arbitrary command or client-provided filesystem path is executed by Flask.

Install/configure UiPath Studio and the matching Robot runtime for the project target, then run and validate the workflow in Studio before enabling any automatic runner. The project currently targets Windows and .NET 10. The compatible Studio/Robot release and OCR dependencies must match the installed UiPath release. UiPath PDF and Intelligent OCR dependencies are declared in `project.json`; OCR license/runtime support was not verifiable here.

## Existing Extraction Regression

The saved isolated field-fix output contains the expected vendor (`ABC TECHNOLOGIES`), customer (`Canara Engineering College`), date (`17-12-2026`), subtotal (`3500.00`), tax (`350.00`), and total (`3850.00`). Its older output marks the date `invoice_date_uncertain` because invariant `DateTime.TryParse` can reject day-first dates. `Main.xaml` now validates common day-first, month-first, and named-month formats explicitly. The workflow could not be rebuilt or rerun here because UiPath Studio/Robot and .NET are unavailable; verify the updated validation in Studio before relying on its status change.
