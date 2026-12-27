"""Unit tests for sandboxed file open and atomic save in app.file_store."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from app.file_store import (
    FileConflictError,
    FileNotFoundInSandboxError,
    FileStoreError,
    InvalidPathError,
    open_json_file,
    save_csv_file,
)


def test_open_valid_json_and_auto_extension(tmp_path: Path) -> None:
    sample = tmp_path / "sample.json"
    sample.write_text('{"id": 1}', encoding="utf-8")

    result = open_json_file("sample", tmp_path)
    assert result.content == '{"id": 1}'
    assert result.path == "sample.json"


def test_open_bom_file(tmp_path: Path) -> None:
    sample = tmp_path / "bom.json"
    sample.write_text('{"id": 1}', encoding="utf-8-sig")

    result = open_json_file("bom.json", tmp_path)
    assert result.content == '{"id": 1}'


def test_open_missing_file(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundInSandboxError, match="File not found"):
        open_json_file("missing.json", tmp_path)


@pytest.mark.parametrize(
    "bad_path",
    [
        "",
        "   ",
        "../secret.json",
        "sub/../../secret.json",
        "/etc/passwd",
        "C:\\secret.json",
        "C:secret.json",
        "bad\x00name.json",
        ".",
    ],
)
def test_reject_unsafe_paths(tmp_path: Path, bad_path: str) -> None:
    with pytest.raises(InvalidPathError):
        open_json_file(bad_path, tmp_path)


def test_reject_symlink_escape_for_open_and_save(tmp_path: Path) -> None:
    sandbox = tmp_path / "sandbox"
    sandbox.mkdir()
    outside = tmp_path / "outside.json"
    outside.write_text('{"secret": true}', encoding="utf-8")

    escape_link = sandbox / "escape.json"
    escape_link.symlink_to(outside)

    with pytest.raises(InvalidPathError, match="data folder"):
        open_json_file("escape.json", sandbox)

    escape_csv = sandbox / "escape.csv"
    escape_csv.symlink_to(tmp_path / "outside.csv")

    with pytest.raises(InvalidPathError, match="data folder"):
        save_csv_file("escape.csv", "a\r\n1\r\n", sandbox, overwrite=True)


def test_reject_wrong_extension(tmp_path: Path) -> None:
    with pytest.raises(InvalidPathError, match="Unsupported file extension"):
        open_json_file("notes.txt", tmp_path)

    with pytest.raises(InvalidPathError, match="Unsupported file extension"):
        save_csv_file("notes.json", "a\r\n1\r\n", tmp_path)


def test_open_directory_instead_of_file(tmp_path: Path) -> None:
    (tmp_path / "folder.json").mkdir()
    with pytest.raises(FileStoreError, match="not a regular file"):
        open_json_file("folder.json", tmp_path)


def test_open_oversized_file(tmp_path: Path) -> None:
    big = tmp_path / "big.json"
    big.write_text("x" * 100, encoding="utf-8")
    with pytest.raises(FileStoreError, match="size limit"):
        open_json_file("big.json", tmp_path, max_bytes=20)


def test_open_non_utf8_file(tmp_path: Path) -> None:
    bad = tmp_path / "binary.json"
    bad.write_bytes(b"\xff\xfe\xfa")
    with pytest.raises(FileStoreError, match="not valid UTF-8"):
        open_json_file("binary.json", tmp_path)


def test_save_new_file_with_subfolders_and_bom(tmp_path: Path) -> None:
    result = save_csv_file("nested/out", "a,b\r\n1,2\r\n", tmp_path, bom=True)
    assert result.path == "nested/out.csv"

    written = (tmp_path / "nested" / "out.csv").read_bytes()
    assert written.startswith(b"\xef\xbb\xbf")
    assert list(tmp_path.rglob(".tmp_json2csv_*")) == []


def test_save_empty_refused(tmp_path: Path) -> None:
    with pytest.raises(FileStoreError, match="nothing to save"):
        save_csv_file("out.csv", "   ", tmp_path)


def test_save_oversized_refused(tmp_path: Path) -> None:
    with pytest.raises(FileStoreError, match="size limit"):
        save_csv_file("out.csv", "a,b\r\n1,2\r\n", tmp_path, max_bytes=4)


def test_save_onto_directory_refused(tmp_path: Path) -> None:
    (tmp_path / "dir.csv").mkdir()
    with pytest.raises(FileStoreError, match="not a regular file"):
        save_csv_file("dir.csv", "a\r\n1\r\n", tmp_path, overwrite=True)


def test_save_overwrite_requires_confirmation(tmp_path: Path) -> None:
    target = tmp_path / "existing.csv"
    target.write_bytes(b"old\r\n")

    with pytest.raises(FileConflictError) as exc_info:
        save_csv_file("existing.csv", "new\r\n", tmp_path, overwrite=False)
    assert exc_info.value.path == "existing.csv"
    assert target.read_bytes() == b"old\r\n"

    save_csv_file("existing.csv", "new\r\n", tmp_path, overwrite=True)
    assert target.read_bytes() == b"new\r\n"


def test_save_atomic_cleanup_on_replace_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail_replace(_src: str, _dst: Path) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", fail_replace)

    with pytest.raises(FileStoreError, match="Could not save file"):
        save_csv_file("fail.csv", "a\r\n1\r\n", tmp_path)

    # Ensure temporary file was cleaned up after os.replace failed.
    assert list(tmp_path.iterdir()) == []


def test_save_handles_mkdir_and_unlink_oserror(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail_mkdir(
        self: Path, mode: int = 0o777, parents: bool = False, exist_ok: bool = False
    ) -> None:
        raise OSError("permission denied")

    monkeypatch.setattr(Path, "mkdir", fail_mkdir)
    with pytest.raises(FileStoreError, match="Could not save file"):
        save_csv_file("sub/out.csv", "a\r\n1\r\n", tmp_path)

    monkeypatch.undo()

    def fail_replace(_src: str, _dst: Path) -> None:
        raise OSError("replace failed")

    def fail_unlink(_path: str) -> None:
        raise OSError("unlink failed")

    monkeypatch.setattr(os, "replace", fail_replace)
    monkeypatch.setattr(os, "unlink", fail_unlink)
    with pytest.raises(FileStoreError, match="Could not save file"):
        save_csv_file("fail2.csv", "a\r\n1\r\n", tmp_path)
