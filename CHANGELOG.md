# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- New built-in rule `sk_style_key` (priority 85) masking bare `sk-` / `sk-proj-` /
  `sk-ant-` / `sk-live-` keys that appear with no `api_key=`-style label in front, e.g.
  `key=sk-abcdef1234567890abcdef`.
- New built-in rule `password_quoted` (priority 91) masking quoted passwords that contain
  whitespace, e.g. `password="two words"`.
- Tests covering the new rules plus the password and IPv4 edge cases.
- CI pipeline (`.github/workflows/ci.yml`) running ruff, flake8, mypy and pytest on
  Python 3.10, 3.11 and 3.12 for every push and pull request.
- `CONTRIBUTING.md` covering environment setup, the rule-adding workflow, priorities, code
  style and the pull request checklist.
- GitHub issue forms for bug reports, feature requests and rule requests, plus a pull
  request template.
- `docs/good_first_issues.md` with five scoped issues, each listing the files to touch and
  the commands that prove the work is done.

### Changed

- Minimum supported Python is now 3.10, in `requires-python`, the classifier list, the
  black/ruff `target-version` and mypy's `python_version`.
- Type annotations use built-in generics (`list[str]`, `str | None`) and import `Sequence` /
  `Mapping` / `Callable` from `collections.abc`; no behaviour change.
- `sdm text` and `sdm file` read and write through `sys.stdin.buffer` / `sys.stdout.buffer`
  instead of the deprecated `click.get_binary_stream`. Behaviour is unchanged, but the
  commands no longer depend on a click API scheduled for removal.

### Fixed

- `api_key` now matches upper-case environment variable names such as
  `OPENAI_API_KEY=...`, `ANTHROPIC_API_KEY=...` and `X-API-KEY: ...`, which the previous
  `\b`-anchored pattern silently missed.
- `password_assignment` now matches `DB_PASSWORD=` / `DB_PASSWD=` style names for the
  same reason.
- `ipv4` no longer matches version-like strings (`v1.2.3.4`, `1.2.3.4.5`) and no longer
  leaves out-of-range octets (`999.1.1.1`) partially matched.

### Planned

- `sdm scan` for recursive directory masking.
- Diff-aware masking for CI pipelines and a GitHub Action.
- Machine-readable JSON reports.

## [0.1.0] - 2026-12-14

First public skeleton release: the masking engine, the CLI surface and the built-in rule
set are functional end to end.

### Added

- **Masking engine** (`sdm.engine`)
  - Single-pass regex masking over a rule list.
  - Priority-based resolution of overlapping matches (higher priority wins, then the
    leftmost/longest match).
  - `\1` / `\g<name>` back-reference templates in replacements.
  - `dry-run` mode returning a list of hits with rule name, priority, offsets, original
    value and would-be replacement, leaving the input text untouched.
  - Reusable `MaskingEngine` bound to an already prepared rule set.
- **Rule handling** (`sdm.rules`)
  - YAML rule loading with strict validation: `name` / `pattern` / `replacement` /
    `priority` / `enabled` (plus optional `description`).
  - Clear errors for missing fields, unknown fields, invalid regexes and duplicate names.
  - Merging of built-in and user rules: a user rule with the same name replaces the
    built-in one; identical `(pattern, replacement)` pairs are deduplicated.
- **CLI** (`sdm.cli`, entry point `sdm`)
  - `sdm text` — mask stdin to stdout, with `--dry-run`.
  - `sdm file` — write a masked copy (default `.redacted` suffix), with `--suffix`,
    `--output`, `--in-place`, `--force`, `--dry-run`, `--quiet`.
  - `sdm config` — print the effective rules as a table, YAML or JSON, validate them, or
    dump the built-in rule file.
  - `--version` / `--help` for the whole CLI, per-command help with examples.
- **Built-in rule set** (`sdm/default_rules.yaml`): private key blocks, JWT tokens,
  bearer tokens, API-key assignments, password assignments, e-mail addresses, IPv4
  addresses.
- **Tests**: pytest suites for the engine and the rule loader (empty input, no match,
  multiple matches, priority resolution, dry-run, built-in rule behaviour, validation
  failures).
- **Project scaffolding**: `pyproject.toml` (setuptools, runtime + `dev` extras),
  README, MIT license, changelog, Python `.gitignore`, linter configuration.

[Unreleased]: https://github.com/Chrisschrub/sdm-cli/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/Chrisschrub/sdm-cli/releases/tag/v0.1.0
