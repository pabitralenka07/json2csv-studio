"""Sandboxed file open and atomic save helpers (no Flask imports)."""

from __future__ import annotations

import os
import tempfile
from contextlib import suppress
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import NamedTuple

from app.config import (
    CSV_EXTENSION,
    JSON_EXTENSION,
    MAX_FILE_BYTES,
    MSG_CSV_SAVE_EMPTY,
    MSG_EXTENSION_INVALID,
    MSG_FILE_DECODE_ERROR,
    MSG_FILE_EXISTS,
    MSG_FILE_NOT_FOUND,
    MSG_FILE_SAVE_FAILED,
    MSG_FILE_TOO_LARGE,
    MSG_PATH_EMPTY,
    MSG_PATH_INVALID,
    MSG_PATH_NOT_FILE,
    MSG_PATH_OUTSIDE_SANDBOX,
)


class FileStoreError(Exception):
    """Base error for sandboxed file operations."""


class InvalidPathError(FileStoreError):
    """Raised when a caller supplies an unsafe, invalid, or escaping path."""


class FileNotFoundInSandboxError(FileStoreError):
    """Raised when a requested file does not exist inside the sandbox."""


class FileConflictError(FileStoreError):
    """Raised when saving would overwrite an existing file without confirmation."""

    def __init__(self, message: str, *, path: str) -> None:
        super().__init__(message)
        self.path = path


class FileReadResult(NamedTuple):
    """Decoded file contents and sandbox-relative POSIX path."""

    content: str
    path: str


class FileSaveResult(NamedTuple):
    """Result of saving a file inside the sandbox."""

    path: str


def _resolve_sandbox_path(
    raw_path: str,
    sandbox_dir: Path,
    *,
    expected_ext: str,
) -> tuple[Path, str]:
    """Validate a user-supplied relative path and resolve it inside the sandbox.

    Security checks performed before any filesystem read or write:
    1. Reject empty paths and null bytes (prevents C-level string truncation).
    2. Reject backslashes, Windows drive letters, and leading slashes (blocks
       absolute paths across both POSIX and Windows conventions).
    3. Reject '..' path segments up front before normalization.
    4. Enforce the expected extension (auto-appending if omitted).
    5. Resolve symlinks on both the sandbox root and target path, then verify
       with Path.is_relative_to() that no symlink or path escapes the sandbox.
    """
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise InvalidPathError(MSG_PATH_EMPTY)

    cleaned = raw_path.strip()

    # Null bytes can truncate paths in low-level system calls.
    if "\x00" in cleaned:
        raise InvalidPathError(MSG_PATH_INVALID)

    # Reject drive prefixes (e.g. C:foo) and Windows separators so paths stay
    # predictable relative POSIX paths on every OS.
    if "\\" in cleaned or PureWindowsPath(cleaned).drive:
        raise InvalidPathError(MSG_PATH_OUTSIDE_SANDBOX)

    # Reject absolute paths pointing to the host filesystem root.
    if cleaned.startswith("/"):
        raise InvalidPathError(MSG_PATH_OUTSIDE_SANDBOX)

    posix_path = PurePosixPath(cleaned)
    if ".." in posix_path.parts or not posix_path.parts or not posix_path.name:
        raise InvalidPathError(MSG_PATH_OUTSIDE_SANDBOX)

    # Auto-append the expected extension when omitted; reject mismatched ones.
    suffix = posix_path.suffix.lower()
    if suffix == "":
        posix_path = posix_path.with_name(f"{posix_path.name}{expected_ext}")
    elif suffix != expected_ext:
        raise InvalidPathError(MSG_EXTENSION_INVALID.format(expected=expected_ext))

    sandbox_root = sandbox_dir.resolve()
    candidate = sandbox_root / posix_path

    # Resolve all symlinks (even on non-existent targets) so symlinks inside
    # the sandbox that point outside cannot be followed for reads or writes.
    resolved_target = candidate.resolve()
    if not resolved_target.is_relative_to(sandbox_root) or resolved_target == sandbox_root:
        raise InvalidPathError(MSG_PATH_OUTSIDE_SANDBOX)

    relative_posix = resolved_target.relative_to(sandbox_root).as_posix()
    return resolved_target, relative_posix


def open_json_file(
    raw_path: str,
    sandbox_dir: Path,
    *,
    max_bytes: int = MAX_FILE_BYTES,
) -> FileReadResult:
    """Open and UTF-8 decode a JSON file inside the configured sandbox folder."""
    target, relative_posix = _resolve_sandbox_path(
        raw_path, sandbox_dir, expected_ext=JSON_EXTENSION
    )

    if not target.exists():
        raise FileNotFoundInSandboxError(MSG_FILE_NOT_FOUND)

    if not target.is_file():
        raise FileStoreError(MSG_PATH_NOT_FILE)

    if target.stat().st_size > max_bytes:
        limit_mb = max_bytes // (1024 * 1024) or 1
        raise FileStoreError(MSG_FILE_TOO_LARGE.format(limit_mb=limit_mb))

    try:
        # utf-8-sig transparently strips an optional UTF-8 BOM if present.
        content = target.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as exc:
        raise FileStoreError(MSG_FILE_DECODE_ERROR) from exc

    return FileReadResult(content=content, path=relative_posix)


def save_csv_file(
    raw_path: str,
    content: str,
    sandbox_dir: Path,
    *,
    overwrite: bool = False,
    bom: bool = False,
    max_bytes: int = MAX_FILE_BYTES,
) -> FileSaveResult:
    """Atomically write CSV content to a file inside the sandbox folder."""
    if not isinstance(content, str) or not content.strip():
        raise FileStoreError(MSG_CSV_SAVE_EMPTY)

    target, relative_posix = _resolve_sandbox_path(
        raw_path, sandbox_dir, expected_ext=CSV_EXTENSION
    )

    encoding = "utf-8-sig" if bom else "utf-8"
    if len(content.encode(encoding)) > max_bytes:
        limit_mb = max_bytes // (1024 * 1024) or 1
        raise FileStoreError(MSG_FILE_TOO_LARGE.format(limit_mb=limit_mb))

    if target.exists():
        if not target.is_file():
            raise FileStoreError(MSG_PATH_NOT_FILE)
        if not overwrite:
            raise FileConflictError(
                MSG_FILE_EXISTS.format(path=relative_posix), path=relative_posix
            )

    try:
        target.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise FileStoreError(MSG_FILE_SAVE_FAILED) from exc

    # Write into a temporary file in the same directory so os.replace() is
    # atomic on POSIX filesystems and leaves no partial file on failure.
    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding=encoding,
            newline="",
            dir=target.parent,
            prefix=".tmp_json2csv_",
            suffix=CSV_EXTENSION,
            delete=False,
        ) as handle:
            tmp_path = handle.name
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())

        os.replace(tmp_path, target)
        tmp_path = None
    except OSError as exc:
        raise FileStoreError(MSG_FILE_SAVE_FAILED) from exc
    finally:
        if tmp_path is not None:
            with suppress(OSError):
                os.unlink(tmp_path)

    return FileSaveResult(path=relative_posix)
