# 🧾 InvoiceIQ: AI Invoice to Excel, with built-in verification

**Turn invoices, receipts and PDFs into clean Excel data in seconds, and know which rows you can trust.**

Accounting teams still type invoices into spreadsheets by hand. InvoiceIQ reads PDFs, scans and phone photos, extracts every field and line item, **checks the arithmetic**, and exports an Excel file where every suspicious value is highlighted and explained.

![InvoiceIQ demo: a batch of invoices is read, checked and exported](docs/demo.gif)

*Full-quality demo video: [`docs/demo.mp4`](docs/demo.mp4)*

## Why it is different

Most "AI invoice extractors" copy whatever the model returns into a spreadsheet. A model that misreads `7,757.16` as `7,775.66` sounds just as confident as one that reads it correctly.

InvoiceIQ verifies every document before export:

| Check | Example of what it catches |
|---|---|
| `qty × unit price = line amount` | a misread quantity or price |
| `sum of lines = subtotal` | a missed or duplicated line item |
| `subtotal + tax + shipping − discount = total` | swapped digits, OCR errors, **mistakes printed by the vendor** |
| dates are valid, due date ≥ invoice date | wrong day/month order |
| required fields present | unreadable invoice numbers or totals |

Documents that pass every check are marked **Verified**. The rest go to a **Review queue** with a plain-English reason, such as *"5,110.69 + tax 383.30 + shipping 25.00 = 5,518.99, but the total is 5,618.99"*.

![Document view: the invoice next to what was read, with the failed check explained](docs/web_document.png)

## Features

- **Any input**: digital PDFs (uses the embedded text), scanned PDFs, JPG/PNG/TIFF/WEBP photos; multi-page and batch uploads.
- **Image clean-up before OCR**: grayscale, upscaling, denoising and automatic deskew for tilted phone photos.
- **Three extraction engines**
  - **Rule-based**: offline, free, no API key; good on standard layouts.
  - **OpenAI** and **Anthropic Claude**: handle any layout; optional *vision mode* sends page images so the model can fix OCR mistakes.
- **Strict schema**: LLM output is forced into a Pydantic schema; numbers like `"$1,234.50"`, `"1.234,50 €"` or `"(45.00)"` are normalised.
- **Excel export**: Summary, Line items, Review queue and Report sheets, with status colours, flagged cells highlighted and the reason attached as a cell comment. See [`docs/sample_export.xlsx`](docs/sample_export.xlsx).
- **Three ways to use it**: a custom web interface, a REST API (FastAPI) and a command line tool, plus an optional Streamlit dashboard.
- **Measured accuracy**: an evaluation script scores every field against ground truth.

## The web interface

A hand-built front end in plain HTML, CSS and JavaScript (no framework, no build step), served by the same FastAPI app.

![Results table with flagged totals](docs/web_results.png)

- **Verification tape**: every document's arithmetic prints line by line on an adding-machine tape, ending in a *Verified* or *Needs review* stamp.
- **Live batch processing**: each invoice is scanned on screen while it is read, and its status updates in the queue as soon as it is checked.
- **Highlighter marks**: values that failed a check are swept with a highlighter, in the table and in the document view.
- **Document view**: a side panel shows the page next to every extracted field, the reason for each flag and the raw OCR text.
- **Accessible and responsive**: keyboard navigation for tabs, rows and the side panel, visible focus, screen-reader labels, mobile layout, and all motion switched off for people who prefer reduced motion.
- **Self-hosted fonts** (Public Sans, Courier Prime), so it looks the same offline.

## Architecture

```
 PDF / image ──► Load & render ──► Clean up (deskew, denoise) ──► Read text
                                                                   │  digital PDF: text layer
                                                                   │  scan / photo: Tesseract OCR
                                                                   ▼
                     Excel / JSON / API ◄── Verify (math & dates) ◄── Extract to schema
                                                                       rules │ OpenAI │ Claude
```

```
src/invoiceiq/
├── schema.py        Pydantic models + robust number parsing
├── ingest.py        PDF/image loading, deskew and clean-up
├── ocr.py           Tesseract OCR with confidence score
├── extractors/
│   ├── rules.py     offline regex baseline
│   └── llm.py       OpenAI and Anthropic, text + vision, schema-forced output
├── validate.py      business-rule checks → Verified / Needs review
├── pipeline.py      load → read → extract → validate, per file and batch
├── export.py        tables and the formatted Excel workbook
├── evaluate.py      field-level accuracy against ground truth
├── api.py           FastAPI service + serves the web interface
├── web/             index.html, styles.css, app.js, fonts
└── cli.py           command line
app.py               optional Streamlit dashboard
streamlit_ui.py      its CSS, animations and HTML blocks
scripts/generate_samples.py   synthetic invoices with known answers
```

## Results

Measured on the 12 included sample invoices (clean images, noisy rotated scans and digital PDFs, two of which contain a deliberate vendor error), with the **offline rule-based engine**:

| Field | Accuracy |
|---|---|
| Invoice number, dates, currency, vendor | 100% |
| Subtotal, tax, shipping, discount | 100% |
| Line items (all rows, qty and amount) | 100% |
| Total | 91.7%: one OCR misread on a noisy scan, **caught by verification** |
| Review routing (every bad document flagged, no good one flagged) | **100%** |
| Bill-to | 33%: side-by-side layouts need an LLM engine |
| **Overall** | **94.2%** in ~0.5 s per page |

Run the same benchmark with an LLM engine:

```bash
python -m invoiceiq.evaluate samples --extractor openai
python -m invoiceiq.evaluate samples --extractor anthropic
```

## Quick start

**Requirements:** Python 3.10+ and [Tesseract OCR](https://tesseract-ocr.github.io/tessdoc/Installation.html)
(`sudo apt install tesseract-ocr`, `brew install tesseract`, or the Windows installer).

```bash
git clone https://github.com/<your-username>/invoiceiq.git
cd invoiceiq
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e ".[app,api,dev]"
cp .env.example .env                                  # add API keys only if you use LLM engines

uvicorn invoiceiq.api:app --app-dir src                # → http://localhost:8000
```

Click **Run the sample batch** for an instant demo. API documentation is at `/docs`.

Prefer a data-science style dashboard? `streamlit run app.py` opens the Streamlit version on port 8501. It shares the same design and motion (custom CSS in `streamlit_ui.py`, fonts served from `static/`): the verification tape, the scanning beam, counting stats and highlighter marks. See [`docs/streamlit_demo.mp4`](docs/streamlit_demo.mp4).

### Docker

```bash
docker compose up --build        # web interface + API on :8000, Streamlit dashboard on :8501
```

### Command line

```bash
invoiceiq samples/ -o export.xlsx                       # offline engine
invoiceiq invoices/*.pdf -o export.xlsx --extractor anthropic
```

```
  OK      invoice_01_scan.jpg
  REVIEW  invoice_03.png      5,110.69 + tax 383.30 + shipping 25.00 = 5,518.99, but the total is 5,618.99
  ...
9/12 verified, 3 need review, 0 failed, 5.3s. Excel: export.xlsx
```

### REST API

```bash
uvicorn invoiceiq.api:app --reload --app-dir src   # docs at http://localhost:8000/docs

curl -F "files=@invoice.pdf" -F "extractor=rules" http://localhost:8000/v1/extract
curl -F "files=@invoice.pdf" http://localhost:8000/v1/extract/excel -o export.xlsx
```

The API makes it easy to connect InvoiceIQ to n8n, Zapier, Make or an ERP: for example, extract every invoice that arrives by email and append verified rows to Google Sheets.

## Jupyter notebook

[`notebooks/InvoiceIQ_walkthrough.ipynb`](notebooks/InvoiceIQ_walkthrough.ipynb) runs the pipeline one step at a time: OCR before and after image clean-up, field extraction, every arithmetic check, the batch result, accuracy charts and the Excel export.

```bash
pip install -e ".[notebook]"
jupyter lab notebooks/InvoiceIQ_walkthrough.ipynb
```

The notebook is saved with its outputs, so it can also be read directly on GitHub.

## Tests

```bash
pytest -q        # 37 tests: parsing, validation rules, pipeline, Excel output, API and web endpoints
```

Tests generate fresh sample invoices and use a fake extractor in place of the LLM, so they run offline in seconds. CI runs lint and tests on every push.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `OPENAI_API_KEY` / `OPENAI_MODEL` | (none) / `gpt-4o-mini` | OpenAI engine |
| `ANTHROPIC_API_KEY` / `ANTHROPIC_MODEL` | (none) / `claude-haiku-5-5` | Claude engine |
| `TESSERACT_LANG` | `eng` | OCR languages, e.g. `eng+ben` for Bangla |
| `TESSERACT_CONFIG` | `--oem 3 --psm 6` | OCR mode |

## Roadmap

- Bank statements (transaction tables with running-balance checks)
- Per-vendor templates learned from corrections in the review queue
- Direct export to QuickBooks, Xero and Google Sheets
- Confidence scores per field from vision-model log-probabilities

## License

MIT
