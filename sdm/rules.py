"""Loading, validation and merging of YAML rule files.

A rule is a regular expression plus a replacement template. Rule files are
plain YAML so that adding a rule never requires touching Python code:

    version: 1
    rules:
      - name: email
        pattern: '[\\w.+-]+@[\\w-]+\\.[\\w.]+'
        replacement: "[REDACTED_EMAIL]"
        priority: 60
        enabled: true

Both a top-level list and a mapping with a ``rules`` key are accepted.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

#: Priority used when a rule does not declare one.
DEFAULT_PRIORITY = 50

#: File name of the rule set that ships with the package.
DEFAULT_RULES_FILENAME = "default_rules.yaml"

#: Fields every rule must (or may) declare.
REQUIRED_FIELDS: tuple[str, ...] = ("name", "pattern", "replacement")
RULE_FIELDS: tuple[str, ...] = REQUIRED_FIELDS + ("priority", "enabled")
OPTIONAL_FIELDS: tuple[str, ...] = ("description",)

_TRUE_STRINGS = ("true", "yes", "on", "1")
_FALSE_STRINGS = ("false", "no", "off", "0")


class RuleError(Exception):
    """Base class for every rule loading / validation problem."""


class RuleValidationError(RuleError, ValueError):
    """Raised when a single rule definition is not valid."""


@dataclass(frozen=True)
class Rule:
    """A single masking rule.

    :param name: unique identifier; a user rule with the same name overrides
        the built-in rule of that name.
    :param pattern: Python regular expression, compiled with ``re.MULTILINE``.
    :param replacement: replacement template; ``\\1`` / ``\\g<name>`` group
        references are supported.
    :param priority: higher priority wins when two matches overlap.
    :param enabled: disabled rules are loaded but never applied.
    :param description: free-form documentation string.
    """

    name: str
    pattern: str
    replacement: str
    priority: int = DEFAULT_PRIORITY
    enabled: bool = True
    description: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise RuleValidationError("'name' must be a non-empty string")
        if not isinstance(self.pattern, str) or not self.pattern.strip():
            raise RuleValidationError(f"rule {self.name!r}: 'pattern' must be a non-empty string")
        try:
            re.compile(self.pattern)
        except re.error as exc:
            raise RuleValidationError(
                f"rule {self.name!r}: invalid regular expression {self.pattern!r}: {exc}"
            ) from exc
        if not isinstance(self.replacement, str):
            raise RuleValidationError(f"rule {self.name!r}: 'replacement' must be a string")
        if isinstance(self.priority, bool) or not isinstance(self.priority, int):
            raise RuleValidationError(f"rule {self.name!r}: 'priority' must be an integer")
        if not isinstance(self.enabled, bool):
            raise RuleValidationError(f"rule {self.name!r}: 'enabled' must be a boolean")
        if not isinstance(self.description, str):
            raise RuleValidationError(f"rule {self.name!r}: 'description' must be a string")

    def to_dict(self) -> dict[str, Any]:
        """Return a YAML/JSON friendly representation of the rule."""
        return {
            "name": self.name,
            "pattern": self.pattern,
            "replacement": self.replacement,
            "priority": self.priority,
            "enabled": self.enabled,
            "description": self.description,
        }

    @classmethod
    def from_dict(cls, data: Any, index: int | None = None) -> Rule:
        """Build a :class:`Rule` from a raw mapping, raising on bad input."""
        where = f"rule #{index}" if index is not None else "rule"
        if not isinstance(data, Mapping):
            raise RuleValidationError(f"{where}: expected a mapping, got {type(data).__name__}")

        unknown = sorted(set(data) - set(RULE_FIELDS) - set(OPTIONAL_FIELDS))
        if unknown:
            raise RuleValidationError(f"{where}: unknown field(s): {', '.join(unknown)}")
        for field_name in REQUIRED_FIELDS:
            if field_name not in data:
                raise RuleValidationError(f"{where}: missing required field {field_name!r}")

        raw_name = data["name"]
        if not isinstance(raw_name, str) or not raw_name.strip():
            raise RuleValidationError(f"{where}: 'name' must be a non-empty string")
        name = raw_name.strip()
        where = f"rule #{index} ({name})" if index is not None else f"rule ({name})"

        pattern = data["pattern"]
        if not isinstance(pattern, str) or not pattern.strip():
            raise RuleValidationError(f"{where}: 'pattern' must be a non-empty string")
        try:
            re.compile(pattern)
        except re.error as exc:
            raise RuleValidationError(f"{where}: invalid regex {pattern!r}: {exc}") from exc

        replacement = data["replacement"]
        if not isinstance(replacement, str):
            raise RuleValidationError(f"{where}: 'replacement' must be a string")

        priority = data.get("priority", DEFAULT_PRIORITY)
        if isinstance(priority, bool) or not isinstance(priority, int):
            raise RuleValidationError(f"{where}: 'priority' must be an integer")

        enabled = data.get("enabled", True)
        if isinstance(enabled, str):
            enabled = _to_bool(enabled, where)
        if not isinstance(enabled, bool):
            raise RuleValidationError(f"{where}: 'enabled' must be a boolean")

        description = data.get("description", "")
        if description is None:
            description = ""
        if not isinstance(description, str):
            raise RuleValidationError(f"{where}: 'description' must be a string")

        return cls(
            name=name,
            pattern=pattern,
            replacement=replacement,
            priority=priority,
            enabled=enabled,
            description=description,
        )


def _to_bool(value: str, where: str) -> bool:
    lowered = value.strip().lower()
    if lowered in _TRUE_STRINGS:
        return True
    if lowered in _FALSE_STRINGS:
        return False
    raise RuleValidationError(f"{where}: 'enabled' must be a boolean, got {value!r}")


def parse_rules(content: str) -> list[Rule]:
    """Parse rule definitions from a YAML string."""
    if not isinstance(content, str):
        raise RuleError("rule content must be a string")
    try:
        data: Any = yaml.safe_load(content)
    except yaml.YAMLError as exc:
        raise RuleError(f"invalid YAML: {exc}") from exc

    if data is None:
        raise RuleError("rule file is empty")

    if isinstance(data, Mapping):
        if "rules" not in data:
            raise RuleError("rule file must contain a 'rules' list or be a top-level list")
        data = data["rules"]

    if isinstance(data, (str, bytes)) or not isinstance(data, Sequence):
        raise RuleError("'rules' must be a list of rule mappings")

    entries = list(data)
    if not entries:
        raise RuleError("no rules found in the rule file")

    rules = [Rule.from_dict(entry, index=pos) for pos, entry in enumerate(entries, start=1)]

    seen: dict[str, int] = {}
    for pos, rule in enumerate(rules, start=1):
        key = rule.name.casefold()
        if key in seen:
            raise RuleError(
                f"duplicate rule name {rule.name!r} (rule #{seen[key]} and rule #{pos})"
            )
        seen[key] = pos
    return rules


def load_rules(path: str | Path) -> list[Rule]:
    """Load and validate a rule file from disk."""
    rule_path = Path(path).expanduser()
    if not rule_path.is_file():
        raise RuleError(f"rule file not found: {rule_path}")
    try:
        content = rule_path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise RuleError(f"{rule_path}: rule file is not valid UTF-8: {exc}") from exc
    except OSError as exc:
        raise RuleError(f"cannot read rule file {rule_path}: {exc}") from exc
    try:
        return parse_rules(content)
    except RuleError as exc:
        raise RuleError(f"{rule_path}: {exc}") from exc


def get_default_rules_path() -> Path:
    """Return the path of the built-in rule file shipped with the package."""
    return Path(__file__).resolve().parent / DEFAULT_RULES_FILENAME


def load_default_rules() -> list[Rule]:
    """Load the built-in rule set."""
    path = get_default_rules_path()
    if not path.is_file():
        raise RuleError(f"built-in rule file not found: {path}")
    return load_rules(path)


def merge_rules(defaults: Sequence[Rule], custom: Sequence[Rule]) -> list[Rule]:
    """Merge user rules on top of the built-in ones.

    * A user rule whose name matches a built-in rule replaces it in place, so
      the shipped ordering (and therefore the display order) is preserved.
    * Rules that end up with an identical ``(pattern, replacement)`` pair are
      deduplicated, which keeps concatenated rule files from masking twice.
    """
    merged: list[Rule] = []
    positions: dict[str, int] = {}
    for rule in list(defaults) + list(custom):
        key = rule.name.casefold()
        if key in positions:
            merged[positions[key]] = rule
        else:
            positions[key] = len(merged)
            merged.append(rule)

    deduped: list[Rule] = []
    seen: set = set()
    for rule in merged:
        signature = (rule.pattern, rule.replacement)
        if signature in seen:
            continue
        seen.add(signature)
        deduped.append(rule)
    return deduped


def sort_rules(rules: Sequence[Rule]) -> list[Rule]:
    """Return rules ordered by descending priority, then by name."""
    return sorted(rules, key=lambda rule: (-rule.priority, rule.name.casefold()))
