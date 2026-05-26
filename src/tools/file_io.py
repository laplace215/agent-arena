from __future__ import annotations

from pathlib import Path
from typing import Literal

from .errors import ToolError

FileAction = Literal["read", "write", "list"]


def file_io(
    action: FileAction,
    path: str,
    *,
    content: str | None = None,
    allowed_root: str | Path,
) -> str:
    """Read, write, or list files within ``allowed_root``.

    Paths that resolve outside ``allowed_root`` are rejected.
    """
    root = Path(allowed_root).resolve()
    target = (root / path).resolve()
    try:
        target.relative_to(root)
    except ValueError as exc:
        raise ToolError(f"file_io: path escapes allowed_root: {path}") from exc

    if action == "read":
        if not target.is_file():
            raise ToolError(f"file_io: not a file: {path}")
        return target.read_text(encoding="utf-8")
    if action == "write":
        if content is None:
            raise ToolError("file_io: write requires content")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return f"wrote {len(content)} chars to {path}"
    if action == "list":
        if not target.is_dir():
            raise ToolError(f"file_io: not a directory: {path}")
        return "\n".join(sorted(p.name for p in target.iterdir()))
    raise ToolError(f"file_io: unknown action: {action}")
