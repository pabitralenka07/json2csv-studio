# 🔄 JSON2CSV Studio

A local-first, production-quality Flask web application for bidirectional conversion between **flat JSON records** and **RFC 4180 CSV** using only Python's standard library (`json` & `csv`).

![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![Flask 3.1.3](https://img.shields.io/badge/Flask-3.1.3-000000?logo=flask&logoColor=white)
![Stdlib Only](https://img.shields.io/badge/Converter-Python%20Stdlib-4B8BBE)
![Tests](https://img.shields.io/badge/Tests-59%20passing-2EA44F)

---

## ✨ Features

- **🔁 Bidirectional Conversion**: Switch seamlessly between **JSON → CSV** and **CSV → JSON** in a two-pane workbench.
- **📏 Strict Flat-Record Validation**:
  - Supports a single JSON object or an array of flat objects, collecting the union of keys in first-seen order.
  - Rejects nested objects/arrays, duplicate JSON keys, `NaN`/`Infinity`, empty/duplicate CSV headers, and mismatched row lengths with clear line/column error messages.
  - Preserves exact numeric formatting (e.g., `1.0`, large integers) via custom JSON token parsing.
- **🛡️ Spreadsheet Formula Injection Protection**: Optionally prefixes string cells starting with `=`, `+`, `-`, `@`, `\t`, or `\r` with `'` so Excel/Sheets won't execute them as formulas (while keeping real JSON numbers unprefixed).
- **🧠 Optional Type Inference (CSV → JSON)**: Converts `"true"`, `"false"`, `"null"`, strict integers, and finite floats back into native JSON types while preserving leading-zero strings like `"007"`.
- **📊 Excel-Friendly UTF-8 BOM**: Toggle UTF-8 BOM (`\uFEFF`) for browser CSV downloads and server-side saves.
- **📁 Sandboxed `data/` File I/O**:
  - Open JSON and save CSV inside the server's restricted `data/` directory.
  - Blocks `..` traversal, absolute paths, Windows drive letters, null bytes, and escaping symlinks.
  - Performs atomic writes (`tempfile` + `os.fsync` + `os.replace`) with explicit `409 Conflict` overwrite confirmation.
- **🔒 Hardened HTTP Responses**: Sets `Content-Security-Policy` (`default-src 'self'`, `script-src 'self'`, `object-src 'none'`, `frame-ancestors 'none'`), `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy: no-referrer`.

---

## 🗂️ Project Structure

```text
json2csv-studio/
├── app/
│   ├── __init__.py          # Flask app factory, security headers, 413 handler
│   ├── config.py            # Limits, security headers, and error messages
│   ├── converter.py         # Pure stdlib JSON ↔ CSV conversion engine
│   ├── file_store.py        # Sandboxed path validation & atomic file I/O
│   ├── routes.py            # UI route and JSON API endpoints
│   ├── static/
│   │   ├── css/styles.css   # Application styling
│   │   └── js/app.js        # Vanilla JS UI controller
│   └── templates/
│       └── index.html       # Single-page workbench UI
├── data/
│   └── sample.json          # Sample flat JSON dataset
├── tests/
│   ├── test_converter.py    # Converter unit tests
│   ├── test_file_store.py   # Sandbox & atomic write tests
│   └── test_routes.py       # Flask API integration tests
├── pyproject.toml           # Project, pytest, coverage, and ruff config
└── requirements.txt         # Pinned dependencies
```

---

## 🚀 Quick Start

### 1. Clone & Create a Virtual Environment

```bash
git clone https://github.com/pabitralenka07/json2csv-studio.git
cd json2csv-studio
python3 -m venv .venv
source .venv/bin/activate   # On Windows: .venv\Scripts\activate
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Run the App

```bash
flask --app app run
```

Open **http://127.0.0.1:5000** in your browser. Try loading `sample.json` from the **Data Folder Files** panel!

---

## ⚙️ Configuration & Limits

Defaults are defined in `app/config.py`:

| Setting | Default | Description |
| --- | --- | --- |
| `JSON2CSV_DATA_DIR` | `./data` | Optional env var to override the sandbox directory |
| `MAX_INPUT_BYTES` | `2 MB` | Maximum UTF-8 byte size for JSON/CSV input and sandbox files |
| `MAX_CONTENT_LENGTH` | `2.5 MB` | Maximum HTTP request body size |
| `MAX_RECORDS` | `50,000` | Maximum number of records per conversion |
| `MAX_COLUMNS` | `1,000` | Maximum number of unique columns per conversion |

---

## 🔌 API Reference

All API endpoints accept and return `application/json`.

| Method | Endpoint | Request Body | Success Response |
| --- | --- | --- | --- |
| `GET` | `/` | — | Renders `index.html` |
| `POST` | `/api/convert` | `{"json": "...", "protect_formulas": false}` | `{"ok": true, "csv": "...", "rows": N, "columns": M}` |
| `POST` | `/api/csv-to-json` | `{"csv": "...", "infer_types": false}` | `{"ok": true, "json": "...", "rows": N, "columns": M}` |
| `POST` | `/api/open` | `{"path": "sample.json"}` | `{"ok": true, "content": "...", "path": "sample.json"}` |
| `POST` | `/api/save` | `{"path": "out.csv", "content": "...", "overwrite": false, "bom": false}` | `{"ok": true, "path": "out.csv"}` |

Error responses return `{"ok": false, "error": "..."}` with an appropriate HTTP status (`400`, `404`, `409`, `413`, or `422`).

---

## 🧪 Testing & Code Quality

Run the test suite, coverage report, and linter:

```bash
# Run all tests
pytest

# Run tests with coverage
pytest --cov=app

# Lint with Ruff
ruff check .
```
