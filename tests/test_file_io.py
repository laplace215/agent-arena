from __future__ import annotations

from pathlib import Path

import pytest

from src.tools import ToolError, file_io


def test_write_then_read(tmp_path: Path) -> None:
    file_io("write", "hello.txt", content="hi there", allowed_root=tmp_path)
    assert file_io("read", "hello.txt", allowed_root=tmp_path) == "hi there"


def test_write_creates_parent_dirs(tmp_path: Path) -> None:
    file_io("write", "sub/dir/x.txt", content="x", allowed_root=tmp_path)
    assert (tmp_path / "sub" / "dir" / "x.txt").read_text() == "x"


def test_list(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("a")
    (tmp_path / "b.txt").write_text("b")
    out = file_io("list", ".", allowed_root=tmp_path)
    assert "a.txt" in out and "b.txt" in out


def test_path_escape_rejected(tmp_path: Path) -> None:
    with pytest.raises(ToolError, match="escapes"):
        file_io("read", "../outside", allowed_root=tmp_path)


def test_absolute_path_escape_rejected(tmp_path: Path) -> None:
    with pytest.raises(ToolError, match="escapes"):
        file_io("read", "/etc/passwd", allowed_root=tmp_path)


def test_read_missing(tmp_path: Path) -> None:
    with pytest.raises(ToolError, match="not a file"):
        file_io("read", "missing.txt", allowed_root=tmp_path)


def test_write_requires_content(tmp_path: Path) -> None:
    with pytest.raises(ToolError, match="requires content"):
        file_io("write", "x.txt", allowed_root=tmp_path)
