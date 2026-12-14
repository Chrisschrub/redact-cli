"""Masking engine for Redact CLI.

The text is scanned exactly once: every match of every enabled rule is
collected on the *original* text, overlapping matches are resolved by rule
priority, and only then is the output assembled. Replacement text is never
re-scanned, so a replacement value can not trigger a second masking pass.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from re import Pattern
from typing import Any

from .rules import Rule, sort_rules

__all__ = [
    "EngineError",
    "Hit",
    "MaskResult",
    "MaskingEngine",
    "find_hits",
    "mask",
    "mask_text",
]

#: Flags used when compiling rule patterns.
REGEX_FLAGS = re.MULTILINE


class EngineError(Exception):
    """Raised when the engine can not apply a rule."""


@dataclass(frozen=True)
class Hit:
    """A single match of a rule against a text.

    ``start`` / ``end`` are offsets in the text that was passed to the engine
    (the original text, also in dry-run mode).
    """

    rule: str
    priority: int
    start: int
    end: int
    original: str
    replacement: str

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON friendly representation of the hit."""
        return {
            "rule": self.rule,
            "priority": self.priority,
            "start": self.start,
            "end": self.end,
            "original": self.original,
            "replacement": self.replacement,
        }


@dataclass
class MaskResult:
    """Result of a masking run.

    In dry-run mode :attr:`text` is the untouched input and :attr:`hits`
    describes what *would* have been replaced.
    """

    text: str
    hits: list[Hit] = field(default_factory=list)
    dry_run: bool = False

    @property
    def changed(self) -> bool:
        """``True`` when at least one match was found."""
        return bool(self.hits)

    @property
    def hit_count(self) -> int:
        """Number of matches found."""
        return len(self.hits)


def _compile_rules(rules: Sequence[Rule]) -> list[tuple[Rule, Pattern[str]]]:
    compiled: list[tuple[Rule, Pattern[str]]] = []
    for rule in sort_rules(rules):
        if not rule.enabled:
            continue
        try:
            compiled.append((rule, re.compile(rule.pattern, REGEX_FLAGS)))
        except re.error as exc:  # pragma: no cover - guarded by Rule validation
            raise EngineError(f"rule {rule.name!r} has an invalid pattern: {exc}") from exc
    return compiled


def _expand(match: re.Match[str], replacement: str) -> str:
    """Expand ``\\1`` / ``\\g<name>`` templates, falling back to the literal."""
    try:
        return match.expand(replacement)
    except (re.error, IndexError):
        return replacement


def _resolve(candidates: list[Hit]) -> list[Hit]:
    """Pick a non-overlapping subset, higher priority first, then leftmost."""
    ordered = sorted(
        candidates,
        key=lambda hit: (-hit.priority, hit.start, -(hit.end - hit.start)),
    )
    accepted: list[Hit] = []
    for hit in ordered:
        if any(not (hit.end <= other.start or hit.start >= other.end) for other in accepted):
            continue
        accepted.append(hit)
    accepted.sort(key=lambda hit: hit.start)
    return accepted


def find_hits(text: str, rules: Sequence[Rule]) -> list[Hit]:
    """Return every would-be replacement, ordered by position in ``text``."""
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    candidates: list[Hit] = []
    for rule, pattern in _compile_rules(rules):
        for match in pattern.finditer(text):
            if match.start() == match.end():
                continue
            candidates.append(
                Hit(
                    rule=rule.name,
                    priority=rule.priority,
                    start=match.start(),
                    end=match.end(),
                    original=match.group(0),
                    replacement=_expand(match, rule.replacement),
                )
            )
    return _resolve(candidates)


def _apply(text: str, hits: Sequence[Hit]) -> str:
    pieces: list[str] = []
    cursor = 0
    for hit in hits:
        pieces.append(text[cursor : hit.start])
        pieces.append(hit.replacement)
        cursor = hit.end
    pieces.append(text[cursor:])
    return "".join(pieces)


def mask(text: str, rules: Sequence[Rule], dry_run: bool = False) -> MaskResult:
    """Mask ``text`` with ``rules``.

    :param text: input text; may be empty.
    :param rules: rule list; disabled rules are skipped, ordering by
        ``priority`` is handled internally.
    :param dry_run: when ``True`` the text is left untouched and only the
        hits are reported.
    """
    hits = find_hits(text, rules)
    if dry_run:
        return MaskResult(text=text, hits=hits, dry_run=True)
    return MaskResult(text=_apply(text, hits), hits=hits)


def mask_text(text: str, rules: Sequence[Rule]) -> str:
    """Convenience wrapper returning only the masked text."""
    return mask(text, rules).text


class MaskingEngine:
    """Reusable engine bound to a rule set.

    The rule list is sorted and filtered once, so the same engine can be used
    to mask many texts without re-preparing the rules each time.
    """

    def __init__(self, rules: Sequence[Rule]) -> None:
        self._rules: list[Rule] = [rule for rule in sort_rules(rules) if rule.enabled]

    @property
    def rules(self) -> list[Rule]:
        """Enabled rules, ordered by descending priority."""
        return list(self._rules)

    def scan(self, text: str) -> list[Hit]:
        """Return the hits without producing masked output."""
        return find_hits(text, self._rules)

    def mask(self, text: str, dry_run: bool = False) -> MaskResult:
        """Mask ``text``; see :func:`mask`."""
        return mask(text, self._rules, dry_run=dry_run)
