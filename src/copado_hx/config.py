"""Configuration management for copado-hx."""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, MutableMapping, Optional


CONFIG_FILE_NAME = ".copado-hx.json"


DEFAULT_CONFIG: Dict[str, Any] = {
    "version": 1,
    "project": {
        "name": "",
        "source_dir": "force-app",
        "manifest": "manifest/package.xml",
        "mdapi_output_dir": "mdapi",
    },
    "salesforce": {
        "default_org": "",
        "dev_hub": "",
        "integration_org": "",
        "test_level": "RunLocalTests",
    },
    "copado": {
        "username": "",
        "story": "",
        "story_url_template": "",
        "create_story_url": "",
        "command_templates": {
            "auth-set": ["sf", "copado", "auth", "set", "-u", "{username}"],
            "auth-get": ["sf", "copado", "auth", "get"],
            "setup": ["sf", "copado", "setup"],
            "story-commit": ["sf", "copado", "story", "commit", "--story", "{story}"],
            "story-status": ["sf", "copado", "story", "status", "--story", "{story}"],
            "story-promote": ["sf", "copado", "story", "promote", "--story", "{story}"],
            "job-get": ["sf", "copado", "job", "get"],
            "env-list": ["sf", "copado", "env", "list"],
            "repo-list": ["sf", "copado", "repo", "list"],
        },
    },
    "pipeline": {
        "stages": ["retrieve", "validate", "test", "convert", "copado:story-commit"],
    },
}


class ConfigError(RuntimeError):
    """Raised when configuration is missing or invalid."""


def default_config() -> Dict[str, Any]:
    """Return a deep copy of the built-in configuration."""

    return copy.deepcopy(DEFAULT_CONFIG)


def find_config_path(start: Optional[Path] = None) -> Path:
    """Find a project config by walking upward from *start*.

    If no config exists, the path where one should be created in the start
    directory is returned.
    """

    current = (start or Path.cwd()).resolve()
    if current.is_file():
        current = current.parent
    for directory in [current, *current.parents]:
        candidate = directory / CONFIG_FILE_NAME
        if candidate.exists():
            return candidate
    return current / CONFIG_FILE_NAME


def load_config(path: Optional[Path] = None, *, require_existing: bool = False) -> Dict[str, Any]:
    """Load configuration and overlay it on defaults."""

    config_path = path or find_config_path()
    if not config_path.exists():
        if require_existing:
            raise ConfigError(f"Configuration file not found: {config_path}")
        return default_config()

    try:
        with config_path.open("r", encoding="utf-8") as handle:
            loaded = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ConfigError(f"Invalid JSON in {config_path}: {exc}") from exc

    if not isinstance(loaded, dict):
        raise ConfigError(f"Configuration root must be an object: {config_path}")
    return deep_merge(default_config(), loaded)


def save_config(config: Dict[str, Any], path: Optional[Path] = None) -> Path:
    """Persist configuration as formatted JSON."""

    config_path = path or find_config_path()
    config_path.parent.mkdir(parents=True, exist_ok=True)
    with config_path.open("w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2, sort_keys=True)
        handle.write("\n")
    return config_path


def deep_merge(base: Dict[str, Any], overlay: Dict[str, Any]) -> Dict[str, Any]:
    """Recursively merge two dictionaries."""

    for key, value in overlay.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            deep_merge(base[key], value)
        else:
            base[key] = copy.deepcopy(value)
    return base


def get_path(config: Dict[str, Any], dotted_path: str, default: Any = None) -> Any:
    """Read a dotted config path."""

    node: Any = config
    for part in dotted_path.split("."):
        if not isinstance(node, dict) or part not in node:
            return default
        node = node[part]
    return node


def set_path(config: Dict[str, Any], dotted_path: str, value: Any) -> None:
    """Set a dotted config path, creating objects as needed."""

    if not dotted_path or ".." in dotted_path:
        raise ConfigError("Config path must be a non-empty dotted path")

    node: MutableMapping[str, Any] = config
    parts = dotted_path.split(".")
    for part in parts[:-1]:
        child = node.setdefault(part, {})
        if not isinstance(child, dict):
            raise ConfigError(f"Cannot set {dotted_path}: {part} is not an object")
        node = child
    node[parts[-1]] = value


def parse_config_value(raw: str) -> Any:
    """Parse a config value from CLI input.

    JSON is accepted for objects, arrays, booleans, null, and quoted strings.
    Bare values remain strings, which keeps common CLI usage simple.
    """

    stripped = raw.strip()
    if stripped and stripped[0] in "[{\"" or stripped in {"true", "false", "null"}:
        try:
            return json.loads(stripped)
        except json.JSONDecodeError:
            pass
    return raw


def config_context(config: Dict[str, Any], overrides: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """Build string interpolation context for command templates."""

    story = str(get_path(config, "copado.story", "") or "")
    username = str(get_path(config, "copado.username", "") or "")
    source_dir = str(get_path(config, "project.source_dir", "force-app") or "force-app")
    manifest = str(get_path(config, "project.manifest", "manifest/package.xml") or "")
    mdapi_output_dir = str(get_path(config, "project.mdapi_output_dir", "mdapi") or "mdapi")
    default_org = str(get_path(config, "salesforce.default_org", "") or "")
    integration_org = str(get_path(config, "salesforce.integration_org", "") or "")
    dev_hub = str(get_path(config, "salesforce.dev_hub", "") or "")

    context = {
        "story": story,
        "username": username,
        "source_dir": source_dir,
        "manifest": manifest,
        "mdapi_output_dir": mdapi_output_dir,
        "default_org": default_org,
        "integration_org": integration_org,
        "dev_hub": dev_hub,
    }
    if overrides:
        context.update({str(key): str(value) for key, value in overrides.items()})
    return context


_PLACEHOLDER_PATTERN = re.compile(r"{([a-zA-Z_][a-zA-Z0-9_]*)}")


def render_template(template: Iterable[str], context: Dict[str, str]) -> List[str]:
    """Render a command template safely.

    Each template item maps to one argv item. If a placeholder expands to an
    empty value, the item is omitted. When the omitted value follows a flag,
    that flag is omitted too; this lets project-specific templates include
    optional flag/value pairs.
    """

    rendered: List[str] = []
    for item in template:
        missing = [name for name in _PLACEHOLDER_PATTERN.findall(item) if context.get(name, "") == ""]
        if missing:
            if rendered and rendered[-1].startswith("-"):
                rendered.pop()
            continue
        rendered.append(item.format_map(_SafeFormat(context)))
    return rendered


class _SafeFormat(dict):
    def __missing__(self, key: str) -> str:
        raise ConfigError(f"Missing template variable: {key}")


def parse_template_vars(values: Optional[List[str]]) -> Dict[str, str]:
    """Parse KEY=VALUE template variables."""

    parsed: Dict[str, str] = {}
    for value in values or []:
        if "=" not in value:
            raise ConfigError(f"Template variable must be KEY=VALUE: {value}")
        key, raw = value.split("=", 1)
        if not key:
            raise ConfigError(f"Template variable key cannot be empty: {value}")
        parsed[key] = raw
    return parsed
