"""External process execution helpers."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional


class CommandError(RuntimeError):
    """Raised when an external command fails."""


@dataclass
class CommandResult:
    args: List[str]
    returncode: int
    stdout: str = ""
    stderr: str = ""
    dry_run: bool = False


class CommandRunner:
    """Run subprocesses with consistent output and dry-run behavior."""

    def __init__(self, *, dry_run: bool = False, verbose: bool = False, env: Optional[Dict[str, str]] = None) -> None:
        self.dry_run = dry_run
        self.verbose = verbose
        self.env = env

    def require(self, executable: str) -> Optional[str]:
        """Return the executable path or raise unless running in dry-run mode."""

        found = shutil.which(executable)
        if found:
            return found
        if self.dry_run:
            print(f"[dry-run] missing executable allowed: {executable}")
            return None
        raise CommandError(f"Required executable not found on PATH: {executable}")

    def run(
        self,
        args: Iterable[str],
        *,
        check: bool = True,
        capture: bool = False,
        cwd: Optional[str] = None,
    ) -> CommandResult:
        """Run a command represented as argv."""

        argv = [str(arg) for arg in args if str(arg) != ""]
        if not argv:
            raise CommandError("Cannot run an empty command")

        if self.dry_run:
            print(f"[dry-run] {format_command(argv)}")
            return CommandResult(argv, 0, dry_run=True)

        if self.verbose:
            print(f"+ {format_command(argv)}", file=sys.stderr)

        completed = subprocess.run(
            argv,
            cwd=cwd,
            env=self._env(),
            text=True,
            stdout=subprocess.PIPE if capture else None,
            stderr=subprocess.PIPE if capture else None,
            check=False,
        )
        result = CommandResult(
            argv,
            completed.returncode,
            completed.stdout or "",
            completed.stderr or "",
        )
        if check and completed.returncode != 0:
            detail = f"Command failed ({completed.returncode}): {format_command(argv)}"
            if capture:
                streams = "\n".join(part for part in [result.stdout, result.stderr] if part)
                if streams:
                    detail = f"{detail}\n{streams}"
            raise CommandError(detail)
        return result

    def json(self, args: Iterable[str], *, check: bool = True) -> object:
        """Run a command and parse JSON stdout."""

        result = self.run(args, check=check, capture=True)
        if result.dry_run:
            return {}
        try:
            return json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            raise CommandError(f"Command did not return valid JSON: {format_command(result.args)}") from exc

    def _env(self) -> Dict[str, str]:
        merged = os.environ.copy()
        if self.env:
            merged.update(self.env)
        return merged


def format_command(args: Iterable[str]) -> str:
    """Format argv for display without invoking a shell."""

    formatted = []
    for arg in args:
        text = str(arg)
        if not text or any(char.isspace() for char in text):
            formatted.append("'" + text.replace("'", "'\"'\"'") + "'")
        else:
            formatted.append(text)
    return " ".join(formatted)
