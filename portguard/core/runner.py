"""The only place PortGuard starts other programs.

Commands are always argument lists (never shell strings), so user input can
never be interpreted by a shell. Backends receive a runner object, which tests
replace with a fake that records the calls.
"""

from __future__ import annotations

import subprocess
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass
class CommandResult:
    returncode: int
    stdout: str = ""
    stderr: str = ""

    @property
    def ok(self) -> bool:
        return self.returncode == 0


class CommandRunner:
    def run(self, args: Sequence[str], *, timeout: float = 120) -> CommandResult:
        if isinstance(args, str):  # defensive: shell strings are never allowed
            raise TypeError("commands must be argument lists")
        try:
            proc = subprocess.run(
                list(args),
                capture_output=True,
                text=True,
                timeout=timeout,
                shell=False,
                check=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except FileNotFoundError as exc:
            return CommandResult(127, "", str(exc))
        except subprocess.TimeoutExpired:
            return CommandResult(124, "", f"timed out after {timeout}s")
        return CommandResult(proc.returncode, proc.stdout or "", proc.stderr or "")
