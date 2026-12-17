<!-- discovery-metadata: cs=0 xaml=1 deps=3 -->

# InvoiceExtraction Project Context

- Project root: `C:\Bill-Invoice-Extraction\uipath\Solution\InvoiceExtraction`
- Project type: Windows Process; target framework `Windows`; expression language `VisualBasic`; Studio `27.0.208.0`.
- Entry workflow: `Main.xaml`; authored workflow count: 1; coded workflow count: 0.
- Dependencies: `UiPath.System.Activities [26.12.0]`, `UiPath.PDF.Activities [4.7.1]`, `UiPath.IntelligentOCR.Activities [7.7.0]`. The restored graph includes transitive `UiPath.OCR.Activities 4.7.0`; it is not a direct manifest dependency.
- `Main.xaml` accepts `in_InputFolder`, `in_PdfFilePath`, `in_ApiBaseUrl`, and `in_OutputJsonFile`; returns `out_ProcessedCount` and `out_OutputJsonFile`.
- Workflow behavior: native PDF text extraction with UiPath Document OCR fallback, regex/JSON extraction and validation, duplicate check against Flask `GET /invoices`, POST to Flask `POST /invoices`, local diagnostic JSON output, per-file Try/Catch, and summary logging.
- Backend contract: Flask at `http://127.0.0.1:5000`; permanent storage is `C:\Bill-Invoice-Extraction\server\data.json`; uploaded documents are under `C:\Bill-Invoice-Extraction\server\uploads`.
- OCR configuration: set `UiPath Document OCR` API key in Studio Project Settings under `UiPath.OCR.Activities` → `UiPathDocumentOCR`; do not hardcode it in XAML.
- Validation state at discovery write: `Main.xaml` validated cleanly and the project built successfully after the last edit. Runtime smoke test passed with isolated Flask test data; real backend data and uploads were unchanged.
