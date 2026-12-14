# Redact CLI

[![CI](https://github.com/Chrisschrub/redact-cli/actions/workflows/ci.yml/badge.svg)](https://github.com/Chrisschrub/redact-cli/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12-blue)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)


**Redact CLI** (Sensitive Data Masking) is a tiny, rule-driven command line tool that masks
sensitive values — API keys, e-mail addresses, IPv4 addresses, JWTs, bearer tokens and
password assignments — before you paste a log, a config dump or a diff anywhere public.

It ships with a rule set that already covers the usual suspects, so it does something
useful with no configuration at all. Extra rules are plain YAML — adding one never means
touching Python. When two matches overlap the higher priority rule wins, and replacements
are never re-scanned, which keeps repeated runs stable. Every command also takes
`--dry-run`, so you can see what would be masked before anything is written to disk.

> Status: v0.1.0 alpha. The engine, the CLI and the built-in rules work and are covered by
> tests. Directory scanning, diff-aware masking and a GitHub Action are still to come.

## Requirements

* Python **3.10+**
* [`click`](https://click.palletsprojects.com/) and [`PyYAML`](https://pyyaml.org/)

## Installation

From a checkout of this repository:

```console
$ pip install -e .
```

With the development tooling (pytest / mypy / flake8 / ruff / black):

```console
$ pip install -e ".[dev]"
```

## Quick start

```console
# mask text from stdin, write the result to stdout
$ echo 'mail me at bob@example.com, my key is api_key = "sk-live-0123456789abcdef"' | sdm text
mail me at [REDACTED_EMAIL], my key is api_key = "[REDACTED_API_KEY]"

# preview what would be masked, without producing output
$ cat app.log | sdm text --dry-run
<stdin>: 2 hit(s)
   1. email                    priority=60  [13:28] 'bob@example.com' -> '[REDACTED_EMAIL]'
   2. api_key                  priority=90  [40:68] 'api_key = "sk-live-0123456789abcd' -> 'api_key = "[REDACTED_API_KEY]"'

# masked copy of a file (app.log -> app.log.redacted)
$ sdm file app.log
app.log -> app.log.redacted (3 hit(s))

# inspect the effective rule set
$ sdm config --validate
OK: 9 rule(s) loaded, 9 enabled
```

## Commands

### `sdm text`

Reads stdin, writes the masked text to stdout. Nothing else is printed, so the command
stays pipeable.

| Option | Description |
| --- | --- |
| `--rules PATH` | YAML rule file merged on top of the built-in rules. |
| `--no-default-rules` | Use `--rules` only. |
| `--dry-run` | Print the hits instead of the masked text. |
| `--encoding ENC` | Encoding used for stdin/stdout (default `utf-8`). |

```console
$ cat app.log | sdm text > app.safe.log
$ cat app.log | sdm text --rules my-rules.yaml --encoding latin-1
```

### `sdm file`

Writes a masked copy of one or more files. The default target name is `<name><suffix>`
with `suffix = .redacted`, e.g. `app.log` → `app.log.redacted`.

| Option | Description |
| --- | --- |
| `--suffix TEXT` | Suffix appended to the file name (default `.redacted`). |
| `--output PATH` | Explicit output path; only valid for a single input file. |
| `--in-place` | Overwrite the input file. **The original content is not backed up.** |
| `--dry-run` | Report the hits, write nothing. |
| `--force` | Overwrite an existing output file. |
| `--encoding ENC` | Encoding used to read and write (default `utf-8`). |
| `--quiet` | Only print errors. |

```console
$ sdm file app.log other.log --suffix .safe
$ sdm file app.log --output clean.log
$ sdm file app.log --dry-run
```

Existing outputs are never overwritten silently: the command fails unless `--force` is
given.

### `sdm config`

Prints or validates the effective rule set (built-in rules merged with `--rules`).

| Option | Description |
| --- | --- |
| `--format [table\|yaml\|json]` | Output format, default `table`. |
| `--validate` | Validate the rule set and exit with a summary. |
| `--builtin` | Print the location and the raw content of the built-in rule file. |
| `--rules PATH` / `--no-default-rules` | Same semantics as for the other commands. |

```console
$ sdm config
$ sdm config --validate
$ sdm config --rules my-rules.yaml --format json
```

## Rule format

A rule file is plain YAML, either a top-level list or a mapping with a `rules` key:

```yaml
version: 1
rules:
  - name: employee_id
    pattern: '\bEMP-\d{6}\b'
    replacement: '[REDACTED_EMPLOYEE_ID]'
    priority: 70
    enabled: true
    description: internal employee identifiers
```

| Field | Required | Description |
| --- | --- | --- |
| `name` | yes | Unique identifier. A user rule with the same name **replaces** the built-in one. |
| `pattern` | yes | Python regular expression, compiled with `re.MULTILINE`. Must compile. |
| `replacement` | yes | Replacement template; `\1` and `\g<name>` back-references are supported. |
| `priority` | no | `50` by default. **Higher wins** when two matches overlap. |
| `enabled` | no | `true` by default. Set to `false` to keep a rule but switch it off. |
| `description` | no | Free-form documentation shown by `sdm config`. |

Unknown fields are rejected, so typos such as `priorty:` fail loudly instead of being ignored.

### Overlap resolution

All enabled rules are matched against the original text in a single pass. When two matches
overlap, the engine keeps the one with the **highest priority**; ties are broken by the
leftmost match and then by the longest match. Replacement text is never re-scanned, so a
replacement value cannot trigger a second masking pass.

## Built-in rules

| Rule | Priority | Masks |
| --- | --- | --- |
| `private_key_block` | 100 | PEM private keys (`-----BEGIN ... PRIVATE KEY-----`) |
| `jwt_token` | 95 | JSON Web Tokens |
| `bearer_token` | 92 | `Bearer <token>` header values |
| `password_quoted` | 91 | quoted passwords that contain whitespace, e.g. `password="two words"` |
| `api_key` | 90 | `api_key=` / `secret_key=` / `access_token=` assignments, including `OPENAI_API_KEY=` style names |
| `password_assignment` | 90 | `password=` / `passwd:` / `pwd=` assignments, including `DB_PASSWORD=` style names |
| `sk_style_key` | 85 | bare `sk-` / `sk-proj-` / `sk-ant-` keys with no `key=` label in front |
| `email` | 60 | e-mail addresses |
| `ipv4` | 50 | IPv4 addresses (version strings and out-of-range octets are left alone) |

## Exit codes

| Code | Meaning |
| --- | --- |
| `0` | Success. |
| `1` | A file could not be processed (unreadable input, existing output without `--force`, …). |
| `2` | Usage error or invalid rule file. |

## Development

```console
$ pip install -e ".[dev]"
$ pytest                 # unit tests
$ black .                # formatting
$ ruff check .           # linting
$ flake8 sdm tests       # style
$ mypy sdm               # type checking
```

CI runs the same four checks (ruff, flake8, mypy, pytest) on Python 3.10, 3.11 and 3.12.
`black` is local-only: run it before committing and the other four stay quiet. Check
`.github/workflows/ci.yml` before adding a tool, otherwise the local run and the pipeline
start to disagree.

Project layout:

```
pyproject.toml
sdm/
  __init__.py            # __version__
  cli.py                 # click commands: text / file / config
  engine.py              # matching, priority resolution, dry-run
  rules.py               # YAML loading, validation, merging
  default_rules.yaml     # built-in rule set (package data)
tests/
  conftest.py            # tmp_path replacement (see the module docstring)
  test_engine.py
  test_rules.py
.github/
  workflows/ci.yml       # ruff + flake8 + mypy + pytest on 3.10 / 3.11 / 3.12
  ISSUE_TEMPLATE/        # bug report, feature request, rule request forms
docs/
  good_first_issues.md   # scoped starter tasks
CHANGELOG.md
CONTRIBUTING.md
SECURITY.md
```

## Roadmap

* **v0.2** — `sdm scan` (directory walk), `--report json` summaries, respect `.gitignore`.
* **v0.3** — diff-aware masking for CI (`sdm diff`), GitHub Action, pre-commit hook.
* **Later** — reversible tokenisation mode, pluggable detectors (entropy based secrets).

## Contributing

Issues and pull requests are welcome. Start with [CONTRIBUTING.md](CONTRIBUTING.md) — it
covers the environment setup, the full flow for adding a YAML rule, and the checks CI runs.
[docs/good_first_issues.md](docs/good_first_issues.md) lists five scoped issues that need no
prior knowledge of the engine. Security problems go through [SECURITY.md](SECURITY.md)
rather than the issue tracker.

## License

MIT — see [LICENSE](LICENSE).
