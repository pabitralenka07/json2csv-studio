"""Flask application factory for JSON2CSV."""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from flask import Flask, Response, jsonify
from werkzeug.exceptions import RequestEntityTooLarge

from app.config import (
    DEFAULT_SANDBOX_DIR,
    MAX_COLUMNS,
    MAX_CONTENT_LENGTH,
    MAX_INPUT_BYTES,
    MAX_RECORDS,
    MSG_PAYLOAD_TOO_LARGE,
    SECURITY_HEADERS,
)
from app.routes import bp


def create_app(test_config: Mapping[str, Any] | None = None) -> Flask:
    """Create and configure the Flask application instance."""
    app = Flask(__name__)

    sandbox_env = os.environ.get("JSON2CSV_DATA_DIR")
    sandbox_dir = Path(sandbox_env) if sandbox_env else DEFAULT_SANDBOX_DIR

    app.config.from_mapping(
        SANDBOX_DIR=sandbox_dir.resolve(),
        MAX_CONTENT_LENGTH=MAX_CONTENT_LENGTH,
        MAX_INPUT_BYTES=MAX_INPUT_BYTES,
        MAX_RECORDS=MAX_RECORDS,
        MAX_COLUMNS=MAX_COLUMNS,
    )

    if test_config is not None:
        app.config.from_mapping(test_config)

    Path(app.config["SANDBOX_DIR"]).mkdir(parents=True, exist_ok=True)

    app.register_blueprint(bp)

    @app.after_request
    def add_security_headers(response: Response) -> Response:
        """Attach hardening headers to every HTTP response."""
        for header, value in SECURITY_HEADERS.items():
            response.headers.setdefault(header, value)
        return response

    @app.errorhandler(RequestEntityTooLarge)
    def handle_payload_too_large(_exc: RequestEntityTooLarge) -> tuple[Response, int]:
        """Return a JSON error instead of HTML when MAX_CONTENT_LENGTH is exceeded."""
        return jsonify({"ok": False, "error": MSG_PAYLOAD_TOO_LARGE}), 413

    return app
