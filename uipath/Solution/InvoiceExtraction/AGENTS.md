# Project Guidance

<!-- PROJECT-CONTEXT:START -->
<!-- discovery-metadata: cs=0 xaml=1 deps=3 -->

## InvoiceExtraction Context

- Root: `C:\Bill-Invoice-Extraction\uipath\Solution\InvoiceExtraction`
- Windows Process, Visual Basic expressions, one authored workflow: `Main.xaml`; no coded workflows.
- Dependencies: `UiPath.System.Activities [26.12.0]`, `UiPath.PDF.Activities [4.7.1]`, `UiPath.IntelligentOCR.Activities [7.7.0]`.
- Main inputs: `in_InputFolder`, `in_PdfFilePath`, `in_ApiBaseUrl`, `in_OutputJsonFile`; outputs: `out_ProcessedCount`, `out_OutputJsonFile`.
- Main uses PDF text extraction, UiPath Document OCR fallback, validation-aware JSON construction, Flask duplicate check and POST, local output JSON, per-file error handling, and logging.
- Permanent backend data remains in `C:\Bill-Invoice-Extraction\server\data.json`; uploaded documents remain in `C:\Bill-Invoice-Extraction\server\uploads`. UiPath must not write temporary results to the permanent backend file.
- Before scanned-PDF runs, configure the UiPath Document OCR API key in Studio Project Settings → `UiPath.OCR.Activities` → `UiPathDocumentOCR`; never hardcode the secret.
- Last verified gate: `Main.xaml` validate returned no diagnostics and project build returned `Success: true`. An isolated two-pass runtime test extracted the sample invoice, POSTed once, skipped the duplicate on the second run, and preserved the real backend data and upload count.

<!-- PROJECT-CONTEXT:END -->
