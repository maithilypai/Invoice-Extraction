# Legacy UiPath Project

The files under `uipath\Solution\InvoiceExtraction\` are retained as legacy project assets. The active application no longer launches or depends on this workflow.

Invoice uploads are processed by the Python worker in `server\app.py` using `server\extractor.py`, PyMuPDF, pytesseract, Pillow, and the locally installed Tesseract OCR executable. See the root README for setup and test instructions.
