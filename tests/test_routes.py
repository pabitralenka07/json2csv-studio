"""Integration tests for Flask routes, status codes, validation, and security headers."""

from __future__ import annotations

from pathlib import Path

import pytest
from flask.testing import FlaskClient

from app import create_app


@pytest.fixture()
def client(tmp_path: Path) -> FlaskClient:
    app = create_app({"TESTING": True, "SANDBOX_DIR": tmp_path})
    return app.test_client()


def test_index_page_and_security_headers(client: FlaskClient) -> None:
    res = client.get("/")
    assert res.status_code == 200
    assert b"JSON2CSV" in res.data
    assert res.headers["X-Content-Type-Options"] == "nosniff"
    assert res.headers["X-Frame-Options"] == "DENY"
    assert res.headers["Referrer-Policy"] == "no-referrer"
    assert "script-src 'self'" in res.headers["Content-Security-Policy"]


def test_api_convert_success_and_errors(client: FlaskClient) -> None:
    ok = client.post(
        "/api/convert",
        json={"json": '[{"name": "=1+1", "score": 10}]', "protect_formulas": True},
    )
    assert ok.status_code == 200
    body = ok.get_json()
    assert body == {
        "ok": True,
        "csv": "name,score\r\n'=1+1,10\r\n",
        "rows": 1,
        "columns": 2,
    }

    bad_json = client.post("/api/convert", json={"json": "{bad"})
    assert bad_json.status_code == 422
    assert bad_json.get_json()["ok"] is False

    bad_type = client.post("/api/convert", json={"json": 123})
    assert bad_type.status_code == 400

    malformed = client.post("/api/convert", data="not-json", content_type="application/json")
    assert malformed.status_code == 400


def test_api_csv_to_json_success_and_errors(client: FlaskClient) -> None:
    ok = client.post(
        "/api/csv-to-json",
        json={"csv": "id,active\r\n1,true\r\n", "infer_types": True},
    )
    assert ok.status_code == 200
    body = ok.get_json()
    assert body["ok"] is True
    assert body["rows"] == 1
    assert body["columns"] == 2
    assert '"active": true' in body["json"]

    empty = client.post("/api/csv-to-json", json={"csv": "  "})
    assert empty.status_code == 422

    bad_type = client.post("/api/csv-to-json", json={"csv": "a\r\n1\r\n", "infer_types": "yes"})
    assert bad_type.status_code == 400

    malformed = client.post("/api/csv-to-json", data="[]", content_type="application/json")
    assert malformed.status_code == 400


def test_api_open_and_save_flow(client: FlaskClient, tmp_path: Path) -> None:
    (tmp_path / "sample.json").write_text('[{"id": 1}]', encoding="utf-8")

    opened = client.post("/api/open", json={"path": "sample"})
    assert opened.status_code == 200
    assert opened.get_json() == {"ok": True, "content": '[{"id": 1}]', "path": "sample.json"}

    missing = client.post("/api/open", json={"path": "missing.json"})
    assert missing.status_code == 404
    assert "File not found" in missing.get_json()["error"]

    traversal = client.post("/api/open", json={"path": "../outside.json"})
    assert traversal.status_code == 400

    bad_utf8 = tmp_path / "bad.json"
    bad_utf8.write_bytes(b"\xff\xfe")
    decode_err = client.post("/api/open", json={"path": "bad.json"})
    assert decode_err.status_code == 422

    saved = client.post("/api/save", json={"path": "out", "content": "id\r\n1\r\n"})
    assert saved.status_code == 200
    assert saved.get_json() == {"ok": True, "path": "out.csv"}

    conflict = client.post("/api/save", json={"path": "out.csv", "content": "id\r\n2\r\n"})
    assert conflict.status_code == 409
    assert conflict.get_json()["exists"] is True

    overwritten = client.post(
        "/api/save",
        json={"path": "out.csv", "content": "id\r\n2\r\n", "overwrite": True, "bom": True},
    )
    assert overwritten.status_code == 200
    assert (tmp_path / "out.csv").read_bytes().startswith(b"\xef\xbb\xbf")

    empty_save = client.post("/api/save", json={"path": "empty.csv", "content": ""})
    assert empty_save.status_code == 422

    bad_save_path = client.post(
        "/api/save", json={"path": "/etc/evil.csv", "content": "a\r\n1\r\n"}
    )
    assert bad_save_path.status_code == 400

    bad_open_body = client.post("/api/open", data="bad", content_type="application/json")
    assert bad_open_body.status_code == 400
    bad_open_field = client.post("/api/open", json={"path": 42})
    assert bad_open_field.status_code == 400

    bad_save_body = client.post("/api/save", data="bad", content_type="application/json")
    assert bad_save_body.status_code == 400
    bad_save_field = client.post("/api/save", json={"path": "a.csv", "content": 123})
    assert bad_save_field.status_code == 400


def test_max_content_length_returns_json_413(tmp_path: Path) -> None:
    app = create_app({"TESTING": True, "SANDBOX_DIR": tmp_path, "MAX_CONTENT_LENGTH": 64})
    client = app.test_client()
    res = client.post("/api/convert", json={"json": "x" * 200})
    assert res.status_code == 413
    assert res.get_json()["ok"] is False
