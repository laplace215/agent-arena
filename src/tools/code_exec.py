from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass

from .errors import ToolError


@dataclass(frozen=True)
class CodeResult:
    stdout: str
    stderr: str
    returncode: int


def code_exec(code: str, *, timeout: float = 10.0) -> CodeResult:
    """Run a Python snippet in a subprocess and capture stdout/stderr.

    When ``AGENT_ARENA_USE_FIREJAIL=1`` is set, the call is wrapped with
    ``firejail --net=none --private-tmp``. Timeouts raise ``ToolError``.
    """
    cmd: list[str] = [sys.executable, "-c", code]
    if os.getenv("AGENT_ARENA_USE_FIREJAIL") == "1":
        firejail = shutil.which("firejail")
        if firejail is None:
            raise ToolError("code_exec: firejail requested but not installed")
        cmd = [firejail, "--quiet", "--net=none", "--private-tmp", "--"] + cmd

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise ToolError(f"code_exec: timeout after {timeout}s") from exc
    return CodeResult(stdout=proc.stdout, stderr=proc.stderr, returncode=proc.returncode)
