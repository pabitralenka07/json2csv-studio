"""Flask routes for the JSON2CSV UI and JSON/CSV conversion & file APIs."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from flask import Blueprint, Response, current_app, jsonify, render_template, request

from app.config import (
    MSG_REQUEST_INVALID_FIELDS,
    MSG_REQUEST_INVALID_JSON,
)
from app.converter import ConversionError, convert_csv_to_json, convert_json_to_csv
from app.file_store import (
    FileConflictError,
    FileNotFoundInSandboxError,
    FileStoreError,
    InvalidPathError,
    open_json_file,
    save_csv_file,
)

bp = Blueprint("main", __name__)


def _error_response(
    message: str,
    status_code: int,
    **extra: Any,
) -> tuple[Response, int]:
    """Return a consistent JSON error payload."""
    payload: dict[str, Any] = {"ok": False, "error": message, **extra}
    return jsonify(payload), status_code


def _require_json_object() -> dict[str, Any] | None:
    """Parse the request body as a JSON object, returning None if malformed."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return None
    return data


@bp.get("/")
def index() -> str:
    """Render the single-page JSON2CSV converter interface."""
    return render_template("index.html")


@bp.post("/api/convert")
def api_convert() -> tuple[Response, int]:
    """Convert posted JSON text into RFC 4180 CSV."""
    payload = _require_json_object()
    if payload is None:
        return _error_response(MSG_REQUEST_INVALID_JSON, 400)

    raw_json = payload.get("json")
    protect_formulas = payload.get("protect_formulas", False)

    if not isinstance(raw_json, str) or not isinstance(protect_formulas, bool):
        return _error_response(MSG_REQUEST_INVALID_FIELDS, 400)

    try:
        result = convert_json_to_csv(
            raw_json,
            protect_formulas=protect_formulas,
            max_bytes=int(current_app.config["MAX_INPUT_BYTES"]),
            max_records=int(current_app.config["MAX_RECORDS"]),
            max_columns=int(current_app.config["MAX_COLUMNS"]),
        )
    except ConversionError as exc:
        return _error_response(str(exc), 422)

    return (
        jsonify(
            {
                "ok": True,
                "csv": result.output,
                "rows": result.rows,
                "columns": result.columns,
            }
        ),
        200,
    )


@bp.post("/api/csv-to-json")
def api_csv_to_json() -> tuple[Response, int]:
    """Convert posted CSV text into pretty-printed JSON."""
    payload = _require_json_object()
    if payload is None:
        return _error_response(MSG_REQUEST_INVALID_JSON, 400)

    raw_csv = payload.get("csv")
    infer_types = payload.get("infer_types", False)

    if not isinstance(raw_csv, str) or not isinstance(infer_types, bool):
        return _error_response(MSG_REQUEST_INVALID_FIELDS, 400)

    try:
        result = convert_csv_to_json(
            raw_csv,
            infer_types=infer_types,
            max_bytes=int(current_app.config["MAX_INPUT_BYTES"]),
            max_records=int(current_app.config["MAX_RECORDS"]),
            max_columns=int(current_app.config["MAX_COLUMNS"]),
        )
    except ConversionError as exc:
        return _error_response(str(exc), 422)

    return (
        jsonify(
            {
                "ok": True,
                "json": result.output,
                "rows": result.rows,
                "columns": result.columns,
            }
        ),
        200,
    )


@bp.post("/api/open")
def api_open() -> tuple[Response, int]:
    """Open a JSON file inside the sandboxed data folder."""
    payload = _require_json_object()
    if payload is None:
        return _error_response(MSG_REQUEST_INVALID_JSON, 400)

    raw_path = payload.get("path")
    if not isinstance(raw_path, str):
        return _error_response(MSG_REQUEST_INVALID_FIELDS, 400)

    sandbox_dir = Path(current_app.config["SANDBOX_DIR"])
    max_bytes = int(current_app.config["MAX_INPUT_BYTES"])

    try:
        result = open_json_file(raw_path, sandbox_dir, max_bytes=max_bytes)
    except FileNotFoundInSandboxError as exc:
        return _error_response(str(exc), 404)
    except InvalidPathError as exc:
        return _error_response(str(exc), 400)
    except FileStoreError as exc:
        return _error_response(str(exc), 422)

    return jsonify({"ok": True, "content": result.content, "path": result.path}), 200


@bp.post("/api/save")
def api_save() -> tuple[Response, int]:
    """Save CSV content to a file inside the sandboxed data folder."""
    payload = _require_json_object()
    if payload is None:
        return _error_response(MSG_REQUEST_INVALID_JSON, 400)

    raw_path = payload.get("path")
    content = payload.get("content")
    overwrite = payload.get("overwrite", False)
    bom = payload.get("bom", False)

    if (
        not isinstance(raw_path, str)
        or not isinstance(content, str)
        or not isinstance(overwrite, bool)
        or not isinstance(bom, bool)
    ):
        return _error_response(MSG_REQUEST_INVALID_FIELDS, 400)

    sandbox_dir = Path(current_app.config["SANDBOX_DIR"])
    max_bytes = int(current_app.config["MAX_INPUT_BYTES"])

    try:
        result = save_csv_file(
            raw_path,
            content,
            sandbox_dir,
            overwrite=overwrite,
            bom=bom,
            max_bytes=max_bytes,
        )
    except FileConflictError as exc:
        return _error_response(str(exc), 409, exists=True, path=exc.path)
    except InvalidPathError as exc:
        return _error_response(str(exc), 400)
    except FileStoreError as exc:
        return _error_response(str(exc), 422)

    return jsonify({"ok": True, "path": result.path}), 200
