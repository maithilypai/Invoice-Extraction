# UiPath Invoice Extraction

The existing project remains in `uipath\Solution\InvoiceExtraction\`. `Main.xaml` reads PDF text, uses the configured OCR fallback when needed, extracts invoice fields and items, validates totals, writes diagnostic JSON, and posts results to the authenticated Flask callback. Its extraction logic and project files remain in place.

## Automatic Execution Status

The application creates a persistent processing job after upload and reports **Failed** if no supported UiPath execution runtime is available. It does not claim that extraction ran or save an invoice as processed without a successful callback and database commit.

The inspected environment has no `UiRobot.exe`, `uipcli`, `UiPath.Studio.exe`, or `dotnet` available on `PATH`, and no Orchestrator connection is configured. The project metadata declares Windows, `net10.0`, Studio version `27.0.208.0`, and dependencies on UiPath System, PDF, and Intelligent OCR activities. Automatic execution remains blocked until a compatible Robot/Studio runtime and supported unattended execution connection are installed and configured.

Once that supported runtime is in place, its execution service must supply the PDF path, Flask base URL, job ID, and diagnostic output path to the workflow. The callback at `POST /api/automation/results` requires the shared `AUTOMATION_SHARED_SECRET` in the `X-Automation-Secret` header. The secret must be available to both Flask and the Robot process; it must not be stored in this project. The installed runtime's official invocation must be verified before wiring it to the background processor.

The workflow currently processes PDFs. OCR accuracy depends on the installed UiPath OCR package and its runtime/license configuration; OCR could not be exercised in this environment.

## Existing Extraction Regression

The existing isolated extraction output contains the expected vendor (`ABC TECHNOLOGIES`), customer (`Canara Engineering College`), date (`17-12-2026`), subtotal (`3500.00`), tax (`350.00`), and total (`3850.00`). Date validation in `Main.xaml` explicitly handles day-first, month-first, and named-month formats. The workflow could not be rebuilt or executed here.
