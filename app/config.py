"""Centralized configuration, limits, and user-facing messages for JSON2CSV."""

from __future__ import annotations

from pathlib import Path

# Project and default sandbox paths.
PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent
DEFAULT_SANDBOX_DIR: Path = PROJECT_ROOT / "data"

# Size and structure limits to guard against memory exhaustion and slow requests.
MAX_INPUT_BYTES: int = 2 * 1024 * 1024  # 2 MB raw JSON or CSV text limit
MAX_FILE_BYTES: int = MAX_INPUT_BYTES
# Allow extra room for JSON request envelopes and boolean flags around a 2 MB payload.
MAX_CONTENT_LENGTH: int = 2_621_440  # 2.5 MB HTTP body limit
MAX_RECORDS: int = 50_000
MAX_COLUMNS: int = 1_000

# Allowed file extensions inside the sandbox.
JSON_EXTENSION: str = ".json"
CSV_EXTENSION: str = ".csv"

# Leading characters that spreadsheets interpret as formulas if unescaped.
FORMULA_PREFIXES: tuple[str, ...] = ("=", "+", "-", "@", "\t", "\r")

# HTTP security headers applied to every response.
SECURITY_HEADERS: dict[str, str] = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": (
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self'; "
        "img-src 'self'; "
        "object-src 'none'; "
        "base-uri 'self'; "
        "frame-ancestors 'none'; "
        "form-action 'self'"
    ),
}

# Converter error messages.
MSG_JSON_EMPTY: str = "JSON input is empty"
MSG_JSON_INVALID: str = "Invalid JSON at line {lineno}, column {colno}: {msg}"
MSG_JSON_INVALID_CONSTANT: str = (
    "Invalid JSON constant {value!r}; NaN and Infinity are not supported"
)
MSG_NO_RECORDS: str = "No records to convert"
MSG_TOP_LEVEL_INVALID: str = "Top-level JSON must be an object or an array of objects"
MSG_RECORD_NOT_OBJECT: str = "Record {index} is not an object"
MSG_NESTED_NOT_SUPPORTED: str = (
    'Record {index}, key "{key}": nested objects and arrays are not supported'
)
MSG_DUPLICATE_JSON_KEY: str = 'Duplicate key "{key}" found in JSON object'
MSG_INPUT_TOO_LARGE: str = "Input exceeds the {limit_mb} MB size limit"
MSG_TOO_MANY_RECORDS: str = "Input exceeds the maximum of {max_records} records"
MSG_TOO_MANY_COLUMNS: str = "Input exceeds the maximum of {max_columns} columns"

MSG_CSV_EMPTY: str = "CSV input is empty"
MSG_CSV_INVALID: str = "Invalid CSV formatting: {msg}"
MSG_CSV_HEADER_EMPTY: str = "CSV header cannot contain empty column names"
MSG_CSV_HEADER_DUPLICATE: str = 'Duplicate CSV header "{name}"'
MSG_CSV_ROW_LENGTH: str = "CSV line {line}: expected {expected} fields, got {actual}"

# File store error messages (kept free of absolute server paths).
MSG_FILE_NOT_FOUND: str = "File not found in the data folder"
MSG_PATH_EMPTY: str = "File path is required"
MSG_PATH_INVALID: str = "Invalid file path"
MSG_PATH_OUTSIDE_SANDBOX: str = "Path must stay inside the data folder"
MSG_PATH_NOT_FILE: str = "Target path is not a regular file"
MSG_EXTENSION_INVALID: str = "Unsupported file extension; expected {expected}"
MSG_FILE_TOO_LARGE: str = "File exceeds the {limit_mb} MB size limit"
MSG_FILE_DECODE_ERROR: str = "File is not valid UTF-8 text"
MSG_CSV_SAVE_EMPTY: str = "CSV output is empty, nothing to save"
MSG_FILE_EXISTS: str = 'File "{path}" already exists in the data folder'
MSG_FILE_SAVE_FAILED: str = "Could not save file inside the data folder"

# API request validation error messages.
MSG_REQUEST_INVALID_JSON: str = "Request body must be valid JSON"
MSG_REQUEST_INVALID_FIELDS: str = "Invalid request payload"
MSG_PAYLOAD_TOO_LARGE: str = "Request exceeds the maximum allowed payload size"
