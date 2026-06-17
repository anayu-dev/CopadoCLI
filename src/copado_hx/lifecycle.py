"""Salesforce, Git, and Copado lifecycle command helpers."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional

from .config import ConfigError, config_context, get_path, render_template
from .runner import CommandRunner


@dataclass
class SalesforceOptions:
    org: str = ""
    source_dir: str = ""
    manifest: str = ""
    metadata: Optional[List[str]] = None
    wait: int = 30


def resolve_org(config: Dict[str, object], explicit: str = "", *, integration: bool = False) -> str:
    """Resolve a Salesforce org alias from args or config."""

    if explicit:
        return explicit
    path = "salesforce.integration_org" if integration else "salesforce.default_org"
    org = str(get_path(config, path, "") or "")
    if org:
        return org
    raise ConfigError(
        "No Salesforce org was provided. Pass --org or set salesforce.default_org in .copado-hx.json."
    )


def retrieve_args(config: Dict[str, object], options: SalesforceOptions) -> List[str]:
    """Build `sf project retrieve start` arguments."""

    args = ["sf", "project", "retrieve", "start", "--target-org", resolve_org(config, options.org)]
    add_package_selection(args, config, options)
    args.extend(["--wait", str(options.wait)])
    return args


def deploy_args(
    config: Dict[str, object],
    options: SalesforceOptions,
    *,
    check_only: bool = False,
    test_level: str = "",
    tests: Optional[List[str]] = None,
) -> List[str]:
    """Build `sf project deploy start` arguments."""

    args = ["sf", "project", "deploy", "start", "--target-org", resolve_org(config, options.org, integration=True)]
    add_package_selection(args, config, options)
    if check_only:
        args.append("--dry-run")
    args.extend(["--test-level", test_level or str(get_path(config, "salesforce.test_level", "RunLocalTests"))])
    for test_name in tests or []:
        args.extend(["--tests", test_name])
    args.extend(["--wait", str(options.wait)])
    return args


def validate_args(
    config: Dict[str, object],
    options: SalesforceOptions,
    *,
    test_level: str = "",
    tests: Optional[List[str]] = None,
) -> List[str]:
    """Build validation arguments using deploy dry-run for broad CLI compatibility."""

    return deploy_args(config, options, check_only=True, test_level=test_level, tests=tests)


def apex_test_args(
    config: Dict[str, object],
    *,
    org: str = "",
    suites: Optional[List[str]] = None,
    classes: Optional[List[str]] = None,
    wait: int = 30,
    result_format: str = "human",
    code_coverage: bool = False,
) -> List[str]:
    """Build `sf apex run test` arguments."""

    args = [
        "sf",
        "apex",
        "run",
        "test",
        "--target-org",
        resolve_org(config, org, integration=True),
        "--wait",
        str(wait),
        "--result-format",
        result_format,
    ]
    if code_coverage:
        args.append("--code-coverage")
    for suite in suites or []:
        args.extend(["--suite-names", suite])
    for class_name in classes or []:
        args.extend(["--class-names", class_name])
    return args


def convert_args(config: Dict[str, object], *, source_dir: str = "", output_dir: str = "") -> List[str]:
    """Build `sf project convert source` arguments."""

    return [
        "sf",
        "project",
        "convert",
        "source",
        "--root-dir",
        source_dir or str(get_path(config, "project.source_dir", "force-app")),
        "--output-dir",
        output_dir or str(get_path(config, "project.mdapi_output_dir", "mdapi")),
    ]


def add_package_selection(args: List[str], config: Dict[str, object], options: SalesforceOptions) -> None:
    """Add source, manifest, or metadata selectors to a Salesforce command."""

    metadata = options.metadata or []
    if metadata:
        for item in metadata:
            args.extend(["--metadata", item])
        return

    manifest = options.manifest or str(get_path(config, "project.manifest", "") or "")
    if manifest:
        args.extend(["--manifest", manifest])
        return

    source_dir = options.source_dir or str(get_path(config, "project.source_dir", "force-app"))
    args.extend(["--source-dir", source_dir])


def copado_action_args(config: Dict[str, object], name: str, variables: Optional[Dict[str, str]] = None) -> List[str]:
    """Render a configured Copado command template."""

    templates = get_path(config, "copado.command_templates", {})
    if not isinstance(templates, dict) or name not in templates:
        available = ", ".join(sorted(templates)) if isinstance(templates, dict) else ""
        raise ConfigError(f"Unknown Copado action '{name}'. Available actions: {available}")
    template = templates[name]
    if not isinstance(template, list) or not all(isinstance(part, str) for part in template):
        raise ConfigError(f"Copado action '{name}' must be configured as a list of strings")
    return render_template(template, config_context(config, variables))


def start_git_story(runner: CommandRunner, *, story: str, base: str = "", prefix: str = "story") -> str:
    """Create and checkout a local story branch."""

    if not story:
        raise ConfigError("A story key or ID is required to start a branch")
    branch = f"{prefix}/{slugify(story)}"
    if base:
        runner.run(["git", "checkout", base])
    runner.run(["git", "checkout", "-b", branch])
    return branch


def git_commit(runner: CommandRunner, *, message: str, paths: Optional[Iterable[str]] = None) -> None:
    """Stage paths and create a Git commit."""

    if not message:
        raise ConfigError("A commit message is required")
    selected_paths = list(paths or ["."])
    runner.run(["git", "add", *selected_paths])
    runner.run(["git", "commit", "-m", message])


def slugify(value: str) -> str:
    """Make a safe lowercase branch slug."""

    slug = re.sub(r"[^a-zA-Z0-9._-]+", "-", value.strip().lower()).strip("-")
    return slug or "story"
