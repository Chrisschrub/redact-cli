"""Command line interface for Redact CLI."""

from __future__ import annotations

import json
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import click
import yaml

from . import __version__
from .engine import Hit, MaskingEngine
from .rules import (
    Rule,
    RuleError,
    get_default_rules_path,
    load_default_rules,
    load_rules,
    merge_rules,
    sort_rules,
)

CONTEXT_SETTINGS = {"help_option_names": ["-h", "--help"], "max_content_width": 100}

DEFAULT_SUFFIX = ".redacted"
DEFAULT_ENCODING = "utf-8"

#: Longest pattern shown in the ``sdm config`` table before truncation.
PATTERN_PREVIEW = 58


def _rules_option() -> Callable[..., Any]:
    return click.option(
        "--rules",
        "rules_path",
        type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
        default=None,
        metavar="PATH",
        help="YAML rule file merged on top of the built-in rules.",
    )


def _no_default_rules_option() -> Callable[..., Any]:
    return click.option(
        "--no-default-rules",
        is_flag=True,
        help="Ignore the built-in rule set and use --rules only.",
    )


def _encoding_option() -> Callable[..., Any]:
    return click.option(
        "--encoding",
        default=DEFAULT_ENCODING,
        show_default=True,
        help="Encoding used to read and write text.",
    )


def _safe(value: str) -> str:
    """Make a string safe for terminal output (never raise on odd bytes)."""
    return value.encode("utf-8", "backslashreplace").decode("utf-8")


def _load_rules(rules_path: Path | None, use_defaults: bool) -> list[Rule]:
    try:
        defaults = load_default_rules() if use_defaults else []
        custom = load_rules(rules_path) if rules_path is not None else []
    except RuleError as exc:
        raise click.ClickException(f"rule error: {exc}") from exc

    rules = merge_rules(defaults, custom)
    if not rules:
        raise click.ClickException(
            "no rules available: drop --no-default-rules or pass --rules PATH"
        )
    if not any(rule.enabled for rule in rules):
        raise click.ClickException("every rule is disabled; nothing to mask")
    return rules


def _decode(data: bytes, encoding: str) -> str:
    """Decode bytes, dropping a leading UTF-8 BOM that editors like to add."""
    text = data.decode(encoding, errors="surrogateescape")
    if text.startswith("\ufeff"):
        text = text[1:]
    return text


def _read_stdin(encoding: str) -> str:
    return _decode(sys.stdin.buffer.read(), encoding)


def _write_stdout(text: str, encoding: str) -> None:
    # Go through the binary layer: the text layer would re-encode with the
    # console code page and mangle anything outside it.
    stream = sys.stdout.buffer
    stream.write(text.encode(encoding, errors="surrogateescape"))
    stream.flush()


def _echo_hits(hits: Sequence[Hit], source: str) -> None:
    if not hits:
        click.echo(f"{source}: no sensitive data matched")
        return
    click.echo(f"{source}: {len(hits)} hit(s)")
    for index, hit in enumerate(hits, start=1):
        rule_label = _safe(hit.rule)
        original = _safe(hit.original)
        replacement = _safe(hit.replacement)
        click.echo(
            f"  {index:>2}. {rule_label:<24} priority={hit.priority:<3} "
            f"[{hit.start}:{hit.end}] {original!r} -> {replacement!r}"
        )


def _render_table(rules: Sequence[Rule]) -> str:
    headers = ("NAME", "PRIORITY", "ENABLED", "PATTERN", "REPLACEMENT")
    rows: list[Sequence[str]] = []
    for rule in rules:
        pattern = rule.pattern
        if len(pattern) > PATTERN_PREVIEW:
            pattern = pattern[: PATTERN_PREVIEW - 3] + "..."
        rows.append(
            (
                rule.name,
                str(rule.priority),
                "yes" if rule.enabled else "no",
                pattern,
                rule.replacement,
            )
        )

    widths: list[int] = []
    for column, header in enumerate(headers):
        width = len(header)
        for row in rows:
            width = max(width, len(row[column]))
        widths.append(width)

    lines = ["  ".join(headers[i].ljust(widths[i]) for i in range(len(headers))).rstrip()]
    lines.append("  ".join("-" * widths[i] for i in range(len(headers))))
    for row in rows:
        lines.append(
            "  ".join(row[i].ljust(widths[i]) for i in range(len(headers))).rstrip()
        )
    return "\n".join(lines)


def _destination(
    source: Path, suffix: str, output: Path | None, in_place: bool
) -> Path:
    if output is not None:
        return output
    if in_place:
        return source
    return source.with_name(source.name + suffix)


@click.group(context_settings=CONTEXT_SETTINGS)
@click.version_option(__version__, "-V", "--version", prog_name="sdm")
def cli() -> None:
    """SDM - mask sensitive data before you paste it anywhere.

    A tiny, rule-driven filter for API keys, e-mail addresses, IP addresses,
    tokens and password assignments. Rules live in YAML, so extending the tool
    never requires touching Python code.
    """


@cli.command()
@_rules_option()
@_no_default_rules_option()
@click.option("--dry-run", is_flag=True, help="Only list the hits, do not print masked text.")
@_encoding_option()
def text(rules_path: Path | None, no_default_rules: bool, dry_run: bool, encoding: str) -> None:
    """Mask text read from stdin and write the result to stdout.

    \b
    Examples:
      echo "mail me at bob@example.com" | sdm text
      cat app.log | sdm text --rules my-rules.yaml > app.safe.log
      cat app.log | sdm text --dry-run
    """
    engine = MaskingEngine(_load_rules(rules_path, not no_default_rules))
    result = engine.mask(_read_stdin(encoding), dry_run=dry_run)
    if dry_run:
        _echo_hits(result.hits, "<stdin>")
        return
    _write_stdout(result.text, encoding)


@cli.command()
@click.argument(
    "paths",
    nargs=-1,
    required=True,
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
)
@_rules_option()
@_no_default_rules_option()
@click.option(
    "--suffix",
    default=DEFAULT_SUFFIX,
    show_default=True,
    help="Suffix appended to the input file name.",
)
@click.option(
    "--output",
    "output_path",
    type=click.Path(dir_okay=False, path_type=Path),
    default=None,
    metavar="PATH",
    help="Explicit output path; only valid for a single input file.",
)
@click.option(
    "--in-place",
    is_flag=True,
    help="Overwrite the input file. The original content is NOT backed up.",
)
@click.option("--dry-run", is_flag=True, help="Only list the hits, write nothing.")
@click.option("--force", is_flag=True, help="Overwrite an existing output file.")
@_encoding_option()
@click.option("--quiet", is_flag=True, help="Only print errors.")
def file(
    paths: Sequence[Path],
    rules_path: Path | None,
    no_default_rules: bool,
    suffix: str,
    output_path: Path | None,
    in_place: bool,
    dry_run: bool,
    force: bool,
    encoding: str,
    quiet: bool,
) -> None:
    """Write a masked copy of one or more files.

    \b
    Examples:
      sdm file app.log                    # -> app.log.redacted
      sdm file app.log other.log --suffix .safe
      sdm file app.log --output clean.log
      sdm file app.log --dry-run
    """
    if output_path is not None and len(paths) > 1:
        raise click.UsageError("--output can only be used with a single input file")

    engine = MaskingEngine(_load_rules(rules_path, not no_default_rules))
    failures = 0

    for source in paths:
        try:
            content = _decode(source.read_bytes(), encoding)
        except OSError as exc:
            click.echo(f"error: {source}: {exc}", err=True)
            failures += 1
            continue

        result = engine.mask(content, dry_run=dry_run)
        if dry_run:
            _echo_hits(result.hits, str(source))
            continue

        target = _destination(source, suffix, output_path, in_place)
        if not in_place and target.exists() and not force:
            click.echo(f"error: {target} already exists (use --force to overwrite)", err=True)
            failures += 1
            continue

        try:
            target.write_text(result.text, encoding=encoding, errors="surrogateescape")
        except OSError as exc:
            click.echo(f"error: {target}: {exc}", err=True)
            failures += 1
            continue

        if not quiet:
            click.echo(f"{source} -> {target} ({result.hit_count} hit(s))")

    if failures:
        raise click.ClickException(f"{failures} file(s) failed")


@cli.command(name="config")
@_rules_option()
@_no_default_rules_option()
@click.option(
    "--format",
    "fmt",
    type=click.Choice(["table", "yaml", "json"]),
    default="table",
    show_default=True,
    help="Output format for the effective rule set.",
)
@click.option("--validate", "validate_only", is_flag=True, help="Validate the rule set and exit.")
@click.option("--builtin", "show_builtin", is_flag=True, help="Show the path and content of the built-in rules.")
def config(
    rules_path: Path | None,
    no_default_rules: bool,
    fmt: str,
    validate_only: bool,
    show_builtin: bool,
) -> None:
    """Print or validate the effective rule set.

    \b
    Examples:
      sdm config
      sdm config --validate
      sdm config --rules my-rules.yaml --format yaml
      sdm config --builtin
    """
    if show_builtin:
        builtin = get_default_rules_path()
        click.echo(f"built-in rules: {builtin}")
        click.echo(f"exists: {builtin.is_file()}")
        if builtin.is_file():
            click.echo("")
            click.echo(builtin.read_text(encoding="utf-8").rstrip())
        return

    rules = _load_rules(rules_path, not no_default_rules)
    ordered = sort_rules(rules)

    if validate_only:
        enabled = sum(1 for rule in rules if rule.enabled)
        click.echo(f"OK: {len(rules)} rule(s) loaded, {enabled} enabled")
        return

    if fmt == "table":
        click.echo(_render_table(ordered))
        return

    payload = [rule.to_dict() for rule in ordered]
    if fmt == "json":
        click.echo(json.dumps(payload, indent=2, ensure_ascii=False))
        return
    click.echo(yaml.safe_dump(payload, sort_keys=False, allow_unicode=True).rstrip())


def main() -> None:
    """Console script entry point (``sdm = sdm.cli:main``)."""
    cli(prog_name="sdm")


if __name__ == "__main__":  # pragma: no cover
    main()
