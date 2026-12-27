"""Pure JSON-to-CSV and CSV-to-JSON conversion functions using only stdlib modules."""

from __future__ import annotations

import csv
import io
import json
import math
import re
from typing import Any, NamedTuple

from app.config import (
    FORMULA_PREFIXES,
    MAX_COLUMNS,
    MAX_INPUT_BYTES,
    MAX_RECORDS,
    MSG_CSV_EMPTY,
    MSG_CSV_HEADER_DUPLICATE,
    MSG_CSV_HEADER_EMPTY,
    MSG_CSV_INVALID,
    MSG_CSV_ROW_LENGTH,
    MSG_DUPLICATE_JSON_KEY,
    MSG_INPUT_TOO_LARGE,
    MSG_JSON_EMPTY,
    MSG_JSON_INVALID,
    MSG_JSON_INVALID_CONSTANT,
    MSG_NESTED_NOT_SUPPORTED,
    MSG_NO_RECORDS,
    MSG_RECORD_NOT_OBJECT,
    MSG_TOO_MANY_COLUMNS,
    MSG_TOO_MANY_RECORDS,
    MSG_TOP_LEVEL_INVALID,
)

# Match strict JSON integer and floating-point literals so leading-zero strings
# such as "007" remain strings during CSV-to-JSON type inference.
_INT_PATTERN = re.compile(r"^-?(?:0|[1-9][0-9]*)$")
_FLOAT_PATTERN = re.compile(r"^-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?$")


class ConversionError(ValueError):
    """Raised whenever JSON or CSV input violates conversion rules."""


class ConversionResult(NamedTuple):
    """Converted output text together with row and column counts."""

    output: str
    rows: int
    columns: int


class _JsonNumber:
    """Wrapper holding the exact JSON numeric token text.

    Using a dedicated type with ``parse_int`` and ``parse_float`` preserves
    exact formatting (such as ``1.0`` and arbitrarily large integers) while
    keeping real numbers distinct from JSON strings for formula-injection
    protection (e.g., JSON ``-5`` stays ``-5``, whereas JSON ``"-5"`` is
    escaped when protection is enabled).
    """

    __slots__ = ("raw",)

    def __init__(self, raw: str) -> None:
        self.raw = raw


def _check_input_size(text: str, max_bytes: int) -> None:
    """Ensure input text fits within the configured UTF-8 byte budget."""
    if len(text.encode("utf-8")) > max_bytes:
        limit_mb = max_bytes // (1024 * 1024) or 1
        raise ConversionError(MSG_INPUT_TOO_LARGE.format(limit_mb=limit_mb))


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Build a dict while rejecting duplicate keys inside any JSON object.

    ``json.loads`` silently overwrites earlier keys by default; passing this
    function as ``object_pairs_hook`` surfaces accidental data loss clearly.
    """
    obj: dict[str, Any] = {}
    for key, value in pairs:
        if key in obj:
            raise ConversionError(MSG_DUPLICATE_JSON_KEY.format(key=key))
        obj[key] = value
    return obj


def _reject_invalid_constant(value: str) -> Any:
    """Reject non-standard JSON constants such as NaN and Infinity."""
    raise ConversionError(MSG_JSON_INVALID_CONSTANT.format(value=value))


def _parse_json_records(text: str, *, max_records: int) -> list[dict[str, Any]]:
    """Parse JSON text and validate that the root is a non-empty flat record list."""
    try:
        parsed = json.loads(
            text,
            object_pairs_hook=_reject_duplicate_keys,
            parse_int=_JsonNumber,
            parse_float=_JsonNumber,
            parse_constant=_reject_invalid_constant,
        )
    except json.JSONDecodeError as exc:
        raise ConversionError(
            MSG_JSON_INVALID.format(lineno=exc.lineno, colno=exc.colno, msg=exc.msg)
        ) from exc

    if isinstance(parsed, dict):
        records = [parsed]
    elif isinstance(parsed, list):
        if not parsed:
            raise ConversionError(MSG_NO_RECORDS)
        if len(parsed) > max_records:
            raise ConversionError(MSG_TOO_MANY_RECORDS.format(max_records=max_records))
        for idx, item in enumerate(parsed):
            if not isinstance(item, dict):
                raise ConversionError(MSG_RECORD_NOT_OBJECT.format(index=idx))
        records = parsed
    else:
        raise ConversionError(MSG_TOP_LEVEL_INVALID)

    return records


def _collect_headers(records: list[dict[str, Any]], *, max_columns: int) -> list[str]:
    """Build an ordered union of all keys across records and reject nested values.

    Taking the union of keys in first-seen order avoids dropping fields when
    different records contain optional or sparse keys. Nested objects and arrays
    are rejected explicitly rather than stringified so tabular meaning stays clear.
    """
    seen_headers: dict[str, None] = {}
    for idx, record in enumerate(records):
        for key, value in record.items():
            if isinstance(value, dict | list):
                raise ConversionError(MSG_NESTED_NOT_SUPPORTED.format(index=idx, key=key))
            if key not in seen_headers:
                seen_headers[key] = None
                if len(seen_headers) > max_columns:
                    raise ConversionError(MSG_TOO_MANY_COLUMNS.format(max_columns=max_columns))

    if not seen_headers:
        raise ConversionError(MSG_NO_RECORDS)

    return list(seen_headers.keys())


def _format_cell(value: Any, *, protect_formulas: bool) -> str:
    """Convert a validated scalar JSON value into its CSV string representation."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, _JsonNumber):
        return value.raw

    # Only string cells can contain spreadsheet formula prefixes; JSON numbers
    # (such as -5) were captured as _JsonNumber above and stay unprefixed.
    # Trade-off: prefixing "'" prevents Excel/Sheets formula execution when
    # opened, but alters the literal string value if the CSV is re-imported.
    text = str(value)
    if protect_formulas and text.startswith(FORMULA_PREFIXES):
        return f"'{text}"
    return text


def convert_json_to_csv(
    text: str,
    *,
    protect_formulas: bool = False,
    max_bytes: int = MAX_INPUT_BYTES,
    max_records: int = MAX_RECORDS,
    max_columns: int = MAX_COLUMNS,
) -> ConversionResult:
    """Convert flat JSON text to RFC 4180 CSV along with row and column counts."""
    if not isinstance(text, str) or not text.strip():
        raise ConversionError(MSG_JSON_EMPTY)

    _check_input_size(text, max_bytes)
    records = _parse_json_records(text, max_records=max_records)
    headers = _collect_headers(records, max_columns=max_columns)

    # newline="" prevents Python's universal-newline translation from mangling
    # embedded newlines inside quoted CSV cells when using "\r\n" line endings.
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\r\n", quoting=csv.QUOTE_MINIMAL)
    writer.writerow(headers)

    for record in records:
        row = [_format_cell(record.get(col), protect_formulas=protect_formulas) for col in headers]
        writer.writerow(row)

    return ConversionResult(
        output=buffer.getvalue(),
        rows=len(records),
        columns=len(headers),
    )


def json_to_csv(text: str, *, protect_formulas: bool = False) -> str:
    """Convert flat JSON text (object or array of objects) into RFC 4180 CSV."""
    return convert_json_to_csv(text, protect_formulas=protect_formulas).output


def _infer_csv_value(raw: str) -> Any:
    """Infer JSON scalar types from a CSV cell string when requested."""
    if raw == "true":
        return True
    if raw == "false":
        return False
    if raw == "null":
        return None
    if _INT_PATTERN.match(raw):
        return int(raw)
    if _FLOAT_PATTERN.match(raw) and ("." in raw or "e" in raw or "E" in raw):
        parsed = float(raw)
        if math.isfinite(parsed):
            return parsed
    return raw


def _validate_csv_headers(headers: list[str], *, max_columns: int) -> None:
    """Ensure CSV headers are non-empty, unique, and within column limits."""
    if len(headers) > max_columns:
        raise ConversionError(MSG_TOO_MANY_COLUMNS.format(max_columns=max_columns))

    seen: set[str] = set()
    for name in headers:
        if not name.strip():
            raise ConversionError(MSG_CSV_HEADER_EMPTY)
        if name in seen:
            raise ConversionError(MSG_CSV_HEADER_DUPLICATE.format(name=name))
        seen.add(name)


def convert_csv_to_json(
    text: str,
    *,
    infer_types: bool = False,
    max_bytes: int = MAX_INPUT_BYTES,
    max_records: int = MAX_RECORDS,
    max_columns: int = MAX_COLUMNS,
) -> ConversionResult:
    """Convert CSV text with a header row into pretty-printed JSON and counts."""
    if not isinstance(text, str):
        raise ConversionError(MSG_CSV_EMPTY)

    # Accept pasted or loaded Excel-friendly CSV that starts with a UTF-8 BOM.
    cleaned = text.removeprefix("\ufeff")
    if not cleaned.strip():
        raise ConversionError(MSG_CSV_EMPTY)

    _check_input_size(cleaned, max_bytes)

    buffer = io.StringIO(cleaned, newline="")
    reader = csv.reader(buffer)

    try:
        headers = next(reader)
        _validate_csv_headers(headers, max_columns=max_columns)

        records: list[dict[str, Any]] = []
        expected_cols = len(headers)
        for row in reader:
            if len(row) != expected_cols:
                raise ConversionError(
                    MSG_CSV_ROW_LENGTH.format(
                        line=reader.line_num,
                        expected=expected_cols,
                        actual=len(row),
                    )
                )
            if len(records) >= max_records:
                raise ConversionError(MSG_TOO_MANY_RECORDS.format(max_records=max_records))

            if infer_types:
                record = {col: _infer_csv_value(val) for col, val in zip(headers, row, strict=True)}
            else:
                record = dict(zip(headers, row, strict=True))
            records.append(record)
    except csv.Error as exc:
        raise ConversionError(MSG_CSV_INVALID.format(msg=str(exc))) from exc

    return ConversionResult(
        output=json.dumps(records, indent=2, ensure_ascii=False),
        rows=len(records),
        columns=len(headers),
    )


def csv_to_json(text: str, *, infer_types: bool = False) -> str:
    """Convert CSV text (with header row) to a pretty-printed JSON array."""
    return convert_csv_to_json(text, infer_types=infer_types).output
