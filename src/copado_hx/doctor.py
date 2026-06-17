"""Environment checks for copado-hx."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from typing import Dict, List

from .config import get_path
from .runner import CommandRunner


@dataclass
class Check:
    name: str
    ok: bool
    detail: str


def run_doctor(config: Dict[str, object], runner: CommandRunner) -> List[Check]:
    """Run local environment checks."""

    checks: List[Check] = []
    checks.append(_which("git"))
    checks.append(_which("sf"))

    if checks[-1].ok:
        version = runner.run(["sf", "--version"], check=False, capture=True)
        detail = (version.stdout or version.stderr).strip() or "sf executable found"
        checks.append(Check("sf version", version.returncode == 0, detail))

        copado = runner.run(["sf", "copado", "--help"], check=False, capture=True)
        copado_detail = (copado.stdout or copado.stderr).strip().splitlines()
        checks.append(
            Check(
                "Copado CLI plugin",
                copado.returncode == 0,
                copado_detail[0] if copado_detail else "Run: sf plugins install @copado/copado-cli",
            )
        )
    else:
        checks.append(Check("sf version", False, "Salesforce CLI is not installed"))
        checks.append(Check("Copado CLI plugin", False, "Install sf first, then @copado/copado-cli"))

    story = str(get_path(config, "copado.story", "") or "")
    checks.append(Check("Copado story", bool(story), story or "Set with: copado-hx story set <story-id>"))

    username = str(get_path(config, "copado.username", "") or "")
    checks.append(Check("Copado username", bool(username), username or "Set copado.username or run auth link with --username"))

    default_org = str(get_path(config, "salesforce.default_org", "") or "")
    checks.append(Check("Default org", bool(default_org), default_org or "Set salesforce.default_org or pass --org"))

    source_dir = str(get_path(config, "project.source_dir", "force-app") or "force-app")
    checks.append(Check("Source directory setting", bool(source_dir), source_dir))
    return checks


def print_doctor(checks: List[Check]) -> None:
    """Print checks in a compact human-readable format."""

    width = max(len(check.name) for check in checks) if checks else 0
    for check in checks:
        status = "ok" if check.ok else "missing"
        print(f"{status:7} {check.name:<{width}}  {check.detail}")


def _which(executable: str) -> Check:
    found = shutil.which(executable)
    return Check(executable, bool(found), found or f"{executable} not found on PATH")
