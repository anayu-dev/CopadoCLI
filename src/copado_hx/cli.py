"""Command line interface for copado-hx."""

from __future__ import annotations

import argparse
import json
import sys
import webbrowser
from pathlib import Path
from typing import Dict, List, Optional

from . import __version__
from .config import (
    CONFIG_FILE_NAME,
    ConfigError,
    config_context,
    default_config,
    find_config_path,
    get_path,
    load_config,
    parse_config_value,
    parse_template_vars,
    save_config,
    set_path,
)
from .doctor import print_doctor, run_doctor
from .lifecycle import (
    SalesforceOptions,
    apex_test_args,
    convert_args,
    copado_action_args,
    deploy_args,
    git_commit,
    retrieve_args,
    start_git_story,
    validate_args,
)
from .runner import CommandError, CommandRunner


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="copado-hx",
        description="Terminal-first Copado Source Format lifecycle automation for Salesforce developers.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--config", type=Path, help=f"Path to {CONFIG_FILE_NAME}")
    parser.add_argument("--dry-run", action="store_true", help="Print commands without executing them")
    parser.add_argument("--verbose", action="store_true", help="Print commands before executing them")

    subparsers = parser.add_subparsers(dest="command", required=True)

    init = subparsers.add_parser("init", help="Create a project configuration file")
    init.add_argument("--name", default="", help="Project name")
    init.add_argument("--source-dir", default="force-app", help="Salesforce source directory")
    init.add_argument("--manifest", default="manifest/package.xml", help="Package manifest path")
    init.add_argument("--mdapi-output-dir", default="mdapi", help="Metadata API output directory")
    init.add_argument("--default-org", default="", help="Default Salesforce org alias or username")
    init.add_argument("--integration-org", default="", help="Integration org alias or username")
    init.add_argument("--dev-hub", default="", help="Dev Hub alias or username")
    init.add_argument("--copado-username", default="", help="Copado credential username")
    init.add_argument("--story", default="", help="Current Copado user story key or record ID")
    init.add_argument("--story-url-template", default="", help="Existing story URL template, e.g. https://.../{story}")
    init.add_argument("--create-story-url", default="", help="URL used by `story create`")
    init.add_argument("--force", action="store_true", help="Overwrite an existing config")
    init.set_defaults(func=cmd_init)

    config = subparsers.add_parser("config", help="Read or update project configuration")
    config_sub = config.add_subparsers(dest="config_command", required=True)
    config_show = config_sub.add_parser("show", help="Print effective configuration")
    config_show.add_argument("--json", action="store_true", help="Print JSON")
    config_show.set_defaults(func=cmd_config_show)
    config_get = config_sub.add_parser("get", help="Read a dotted config path")
    config_get.add_argument("path")
    config_get.set_defaults(func=cmd_config_get)
    config_set = config_sub.add_parser("set", help="Set a dotted config path")
    config_set.add_argument("path")
    config_set.add_argument("value")
    config_set.set_defaults(func=cmd_config_set)

    doctor = subparsers.add_parser("doctor", help="Check local Salesforce/Copado tooling")
    doctor.add_argument("--json", action="store_true", help="Print JSON")
    doctor.set_defaults(func=cmd_doctor)

    auth = subparsers.add_parser("auth", help="Authenticate and link CLIs without browser workflow")
    auth_sub = auth.add_subparsers(dest="auth_command", required=True)
    auth_link = auth_sub.add_parser("link", help="Link the current Salesforce org to Copado CLI")
    auth_link.add_argument("--username", "-u", default="", help="Copado/Salesforce username")
    auth_link.set_defaults(func=cmd_auth_link)
    auth_jwt = auth_sub.add_parser("jwt", help="Run `sf org login jwt`")
    auth_jwt.add_argument("--username", required=True)
    auth_jwt.add_argument("--jwt-key-file", required=True)
    auth_jwt.add_argument("--client-id", required=True)
    auth_jwt.add_argument("--alias", default="")
    auth_jwt.add_argument("--set-default", action="store_true")
    auth_jwt.set_defaults(func=cmd_auth_jwt)
    auth_url = auth_sub.add_parser("sfdx-url", help="Run `sf org login sfdx-url`")
    auth_url.add_argument("--sfdx-url-file", required=True)
    auth_url.add_argument("--alias", default="")
    auth_url.add_argument("--set-default", action="store_true")
    auth_url.set_defaults(func=cmd_auth_sfdx_url)

    story = subparsers.add_parser("story", help="Manage local Copado user story context")
    story_sub = story.add_subparsers(dest="story_command", required=True)
    story_set = story_sub.add_parser("set", help="Set the active Copado user story")
    story_set.add_argument("story")
    story_set.set_defaults(func=cmd_story_set)
    story_show = story_sub.add_parser("show", help="Show the active Copado story and URL")
    story_show.set_defaults(func=cmd_story_show)
    story_create = story_sub.add_parser("create", help="Open or print the configured Copado story creation URL")
    story_create.add_argument("--browser", action="store_true", help="Open the configured URL in a browser")
    story_create.set_defaults(func=cmd_story_create)
    story_open = story_sub.add_parser("open", help="Print the active story URL; use --browser to open it")
    story_open.add_argument("--browser", action="store_true", help="Open the active story URL in a browser")
    story_open.set_defaults(func=cmd_story_open)

    retrieve = subparsers.add_parser("retrieve", help="Retrieve metadata with Salesforce CLI")
    add_salesforce_selection_args(retrieve)
    retrieve.add_argument("--org", default="", help="Source org alias or username")
    retrieve.add_argument("--wait", type=int, default=30)
    retrieve.set_defaults(func=cmd_retrieve)

    deploy = subparsers.add_parser("deploy", help="Deploy metadata with Salesforce CLI")
    add_salesforce_selection_args(deploy)
    deploy.add_argument("--org", default="", help="Target org alias or username")
    deploy.add_argument("--check-only", action="store_true", help="Run a deploy dry-run")
    deploy.add_argument("--test-level", default="")
    deploy.add_argument("--tests", action="append", default=[])
    deploy.add_argument("--wait", type=int, default=30)
    deploy.set_defaults(func=cmd_deploy)

    validate = subparsers.add_parser("validate", help="Validate metadata deployment")
    add_salesforce_selection_args(validate)
    validate.add_argument("--org", default="", help="Target org alias or username")
    validate.add_argument("--test-level", default="")
    validate.add_argument("--tests", action="append", default=[])
    validate.add_argument("--wait", type=int, default=30)
    validate.set_defaults(func=cmd_validate)

    test = subparsers.add_parser("test", help="Run Apex tests")
    test.add_argument("--org", default="", help="Target org alias or username")
    test.add_argument("--suite", action="append", default=[], help="Apex test suite name")
    test.add_argument("--class", dest="classes", action="append", default=[], help="Apex test class name")
    test.add_argument("--wait", type=int, default=30)
    test.add_argument("--result-format", default="human", choices=["human", "tap", "junit", "json"])
    test.add_argument("--code-coverage", action="store_true")
    test.set_defaults(func=cmd_test)

    convert = subparsers.add_parser("convert", help="Convert source format to Metadata API format")
    convert.add_argument("--source-dir", default="")
    convert.add_argument("--output-dir", default="")
    convert.set_defaults(func=cmd_convert)

    copado = subparsers.add_parser("copado", help="Run configured Copado CLI actions")
    copado_sub = copado.add_subparsers(dest="copado_command", required=True)
    copado_templates = copado_sub.add_parser("templates", help="List configured Copado action templates")
    copado_templates.set_defaults(func=cmd_copado_templates)
    copado_run = copado_sub.add_parser("run", help="Run a configured Copado action")
    copado_run.add_argument("action")
    copado_run.add_argument("--var", action="append", default=[], help="Template variable KEY=VALUE")
    copado_run.set_defaults(func=cmd_copado_run)
    copado_raw = copado_sub.add_parser("raw", help="Run `sf copado ...` with passthrough args")
    copado_raw.add_argument("args", nargs=argparse.REMAINDER)
    copado_raw.set_defaults(func=cmd_copado_raw)

    git = subparsers.add_parser("git", help="Git helpers for story branches and commits")
    git_sub = git.add_subparsers(dest="git_command", required=True)
    git_start = git_sub.add_parser("start", help="Create a story branch")
    git_start.add_argument("--story", default="")
    git_start.add_argument("--base", default="")
    git_start.add_argument("--prefix", default="story")
    git_start.set_defaults(func=cmd_git_start)
    git_commit_parser = git_sub.add_parser("commit", help="Stage paths and commit")
    git_commit_parser.add_argument("--message", "-m", required=True)
    git_commit_parser.add_argument("paths", nargs="*")
    git_commit_parser.set_defaults(func=cmd_git_commit)

    pipeline = subparsers.add_parser("pipeline", help="Run lifecycle stages")
    pipeline_sub = pipeline.add_subparsers(dest="pipeline_command", required=True)
    pipeline_run = pipeline_sub.add_parser("run", help="Run configured or explicit lifecycle stages")
    pipeline_run.add_argument("--stage", action="append", default=[], help="Stage to run; repeatable")
    pipeline_run.add_argument("--org", default="", help="Org alias or username")
    pipeline_run.add_argument("--story", default="", help="Copado story override")
    pipeline_run.add_argument("--var", action="append", default=[], help="Template variable KEY=VALUE")
    pipeline_run.add_argument("--wait", type=int, default=30)
    pipeline_run.set_defaults(func=cmd_pipeline_run)

    sf = subparsers.add_parser("sf", help="Run Salesforce CLI passthrough")
    sf.add_argument("args", nargs=argparse.REMAINDER)
    sf.set_defaults(func=cmd_sf_raw)

    return parser


def add_salesforce_selection_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--source-dir", default="", help="Source directory selector")
    parser.add_argument("--manifest", default="", help="Package manifest selector")
    parser.add_argument("--metadata", action="append", default=[], help="Metadata selector; repeatable")


def cmd_init(args: argparse.Namespace) -> int:
    path = _config_path(args)
    if path.exists() and not args.force:
        raise ConfigError(f"Configuration already exists: {path}. Use --force to overwrite.")

    config = default_config()
    set_path(config, "project.name", args.name)
    set_path(config, "project.source_dir", args.source_dir)
    set_path(config, "project.manifest", args.manifest)
    set_path(config, "project.mdapi_output_dir", args.mdapi_output_dir)
    set_path(config, "salesforce.default_org", args.default_org)
    set_path(config, "salesforce.integration_org", args.integration_org)
    set_path(config, "salesforce.dev_hub", args.dev_hub)
    set_path(config, "copado.username", args.copado_username)
    set_path(config, "copado.story", args.story)
    set_path(config, "copado.story_url_template", args.story_url_template)
    set_path(config, "copado.create_story_url", args.create_story_url)
    saved = save_config(config, path)
    print(f"Created {saved}")
    return 0


def cmd_config_show(args: argparse.Namespace) -> int:
    config = _load(args)
    if args.json:
        print(json.dumps(config, indent=2, sort_keys=True))
    else:
        print(json.dumps(config, indent=2, sort_keys=True))
    return 0


def cmd_config_get(args: argparse.Namespace) -> int:
    config = _load(args)
    value = get_path(config, args.path)
    if value is None:
        raise ConfigError(f"Config path not found: {args.path}")
    print(json.dumps(value, indent=2, sort_keys=True) if isinstance(value, (dict, list)) else value)
    return 0


def cmd_config_set(args: argparse.Namespace) -> int:
    path = _config_path(args)
    config = load_config(path)
    set_path(config, args.path, parse_config_value(args.value))
    save_config(config, path)
    print(f"Updated {args.path} in {path}")
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    config = _load(args)
    checks = run_doctor(config, _runner(args))
    if args.json:
        print(json.dumps([check.__dict__ for check in checks], indent=2, sort_keys=True))
    else:
        print_doctor(checks)
    return 0 if all(check.ok for check in checks if check.name in {"git", "sf", "sf version", "Copado CLI plugin"}) else 1


def cmd_auth_link(args: argparse.Namespace) -> int:
    config = _load(args)
    username = args.username or str(get_path(config, "copado.username", "") or "")
    if not username:
        raise ConfigError("Pass --username or set copado.username")
    runner = _runner(args)
    runner.run(copado_action_args(config, "auth-set", {"username": username}))
    set_path(config, "copado.username", username)
    save_config(config, _config_path(args))
    return 0


def cmd_auth_jwt(args: argparse.Namespace) -> int:
    command = [
        "sf",
        "org",
        "login",
        "jwt",
        "--username",
        args.username,
        "--jwt-key-file",
        args.jwt_key_file,
        "--client-id",
        args.client_id,
    ]
    if args.alias:
        command.extend(["--alias", args.alias])
    if args.set_default:
        command.append("--set-default")
    _runner(args).run(command)
    return 0


def cmd_auth_sfdx_url(args: argparse.Namespace) -> int:
    command = ["sf", "org", "login", "sfdx-url", "--sfdx-url-file", args.sfdx_url_file]
    if args.alias:
        command.extend(["--alias", args.alias])
    if args.set_default:
        command.append("--set-default")
    _runner(args).run(command)
    return 0


def cmd_story_set(args: argparse.Namespace) -> int:
    path = _config_path(args)
    config = load_config(path)
    set_path(config, "copado.story", args.story)
    save_config(config, path)
    print(f"Active Copado story set to {args.story}")
    return 0


def cmd_story_show(args: argparse.Namespace) -> int:
    config = _load(args)
    story = _story(config)
    print(story)
    url = _story_url(config)
    if url:
        print(url)
    return 0


def cmd_story_create(args: argparse.Namespace) -> int:
    config = _load(args)
    url = str(get_path(config, "copado.create_story_url", "") or "")
    if not url:
        raise ConfigError("Set copado.create_story_url before using story create")
    print(url)
    if args.browser:
        webbrowser.open(url)
    return 0


def cmd_story_open(args: argparse.Namespace) -> int:
    config = _load(args)
    url = _story_url(config)
    if not url:
        raise ConfigError("Set copado.story_url_template, then run story set <story-id>")
    print(url)
    if args.browser:
        webbrowser.open(url)
    return 0


def cmd_retrieve(args: argparse.Namespace) -> int:
    config = _load(args)
    _runner(args).run(retrieve_args(config, _sf_options(args)))
    return 0


def cmd_deploy(args: argparse.Namespace) -> int:
    config = _load(args)
    _runner(args).run(
        deploy_args(
            config,
            _sf_options(args),
            check_only=args.check_only,
            test_level=args.test_level,
            tests=args.tests,
        )
    )
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    config = _load(args)
    _runner(args).run(
        validate_args(
            config,
            _sf_options(args),
            test_level=args.test_level,
            tests=args.tests,
        )
    )
    return 0


def cmd_test(args: argparse.Namespace) -> int:
    config = _load(args)
    _runner(args).run(
        apex_test_args(
            config,
            org=args.org,
            suites=args.suite,
            classes=args.classes,
            wait=args.wait,
            result_format=args.result_format,
            code_coverage=args.code_coverage,
        )
    )
    return 0


def cmd_convert(args: argparse.Namespace) -> int:
    config = _load(args)
    _runner(args).run(convert_args(config, source_dir=args.source_dir, output_dir=args.output_dir))
    return 0


def cmd_copado_templates(args: argparse.Namespace) -> int:
    config = _load(args)
    templates = get_path(config, "copado.command_templates", {})
    print(json.dumps(templates, indent=2, sort_keys=True))
    return 0


def cmd_copado_run(args: argparse.Namespace) -> int:
    config = _load(args)
    _runner(args).run(copado_action_args(config, args.action, parse_template_vars(args.var)))
    return 0


def cmd_copado_raw(args: argparse.Namespace) -> int:
    passthrough = _strip_remainder_separator(args.args)
    if not passthrough:
        raise ConfigError("Pass arguments after `copado raw`, for example: copado-hx copado raw env list")
    _runner(args).run(["sf", "copado", *passthrough])
    return 0


def cmd_git_start(args: argparse.Namespace) -> int:
    config = _load(args)
    story = args.story or _story(config)
    branch = start_git_story(_runner(args), story=story, base=args.base, prefix=args.prefix)
    print(branch)
    return 0


def cmd_git_commit(args: argparse.Namespace) -> int:
    git_commit(_runner(args), message=args.message, paths=args.paths)
    return 0


def cmd_pipeline_run(args: argparse.Namespace) -> int:
    config = _load(args)
    variables = parse_template_vars(args.var)
    if args.story:
        variables["story"] = args.story
    stages = args.stage or list(get_path(config, "pipeline.stages", []) or [])
    if not stages:
        raise ConfigError("No pipeline stages configured")

    runner = _runner(args)
    for stage in stages:
        print(f"==> {stage}")
        if stage == "doctor":
            checks = run_doctor(config, runner)
            print_doctor(checks)
            if any(not check.ok for check in checks if check.name in {"git", "sf", "sf version", "Copado CLI plugin"}):
                raise CommandError("Doctor failed; fix required tools before continuing")
        elif stage == "retrieve":
            runner.run(retrieve_args(config, SalesforceOptions(org=args.org, wait=args.wait)))
        elif stage == "validate":
            runner.run(validate_args(config, SalesforceOptions(org=args.org, wait=args.wait)))
        elif stage == "deploy":
            runner.run(deploy_args(config, SalesforceOptions(org=args.org, wait=args.wait)))
        elif stage == "test":
            runner.run(apex_test_args(config, org=args.org, wait=args.wait))
        elif stage == "convert":
            runner.run(convert_args(config))
        elif stage.startswith("copado:"):
            runner.run(copado_action_args(config, stage.split(":", 1)[1], variables))
        else:
            raise ConfigError(f"Unknown pipeline stage: {stage}")
    return 0


def cmd_sf_raw(args: argparse.Namespace) -> int:
    passthrough = _strip_remainder_separator(args.args)
    if not passthrough:
        raise ConfigError("Pass arguments after `sf`, for example: copado-hx sf org list")
    _runner(args).run(["sf", *passthrough])
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except (ConfigError, CommandError) as exc:
        print(f"copado-hx: error: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("copado-hx: interrupted", file=sys.stderr)
        return 130


def _load(args: argparse.Namespace) -> Dict[str, object]:
    return load_config(_config_path(args))


def _config_path(args: argparse.Namespace) -> Path:
    return args.config or find_config_path()


def _runner(args: argparse.Namespace) -> CommandRunner:
    return CommandRunner(dry_run=args.dry_run, verbose=args.verbose)


def _sf_options(args: argparse.Namespace) -> SalesforceOptions:
    return SalesforceOptions(
        org=args.org,
        source_dir=args.source_dir,
        manifest=args.manifest,
        metadata=args.metadata,
        wait=args.wait,
    )


def _story(config: Dict[str, object]) -> str:
    story = str(get_path(config, "copado.story", "") or "")
    if not story:
        raise ConfigError("No active Copado story. Run: copado-hx story set <story-id>")
    return story


def _story_url(config: Dict[str, object]) -> str:
    story = _story(config)
    template = str(get_path(config, "copado.story_url_template", "") or "")
    if not template:
        return ""
    return template.format_map(config_context(config, {"story": story}))


def _strip_remainder_separator(args: List[str]) -> List[str]:
    return args[1:] if args and args[0] == "--" else args


if __name__ == "__main__":
    raise SystemExit(main())
