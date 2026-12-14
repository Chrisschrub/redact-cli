# Contributing to SDM CLI

Thanks for taking the time to send a patch. This file covers the parts that are not
obvious from the code: how to get a working checkout, how to add a rule without touching
Python, and what a pull request has to contain before it can be merged.

If something here does not match what you see in the repository, treat that as a bug in
this document and open an issue for it.

## Development environment

SDM targets Python 3.10 and newer. The CI matrix runs 3.10, 3.11 and 3.12 on Linux; it is
worth checking a second version locally if you touch anything in `sdm/engine.py`.

```console
$ git clone https://github.com/Chrisschrub/sdm-cli.git
$ cd sdm-cli
$ python -m venv .venv
$ . .venv/bin/activate          # Windows: .venv\Scripts\activate
$ python -m pip install -e ".[dev]"
```

The editable install matters: `sdm` is an entry point defined in `pyproject.toml`, and the
built-in rule file is package data. A plain `pip install .` copies both into site-packages,
so edits to `sdm/default_rules.yaml` would not show up until you reinstall.

Confirm the checkout is healthy before changing anything:

```console
$ python -m pytest -q
$ python -m ruff check .
$ python -m flake8 sdm tests
$ python -m mypy sdm
```

All four commands must pass with no output from the linters. `pytest -q` should report
`94 passed` at the time of writing; the number grows as rules and tests are added, so read
the summary instead of memorising the figure.

Try the tool without installing it:

```console
$ echo 'checkout failed for bob@example.com from 10.0.0.7' | python -m sdm text
checkout failed for [REDACTED_EMAIL] from [REDACTED_IP]
```

## Adding a rule (the short path)

Most contributions are one rule plus one test. No Python is required.

### 1. Pick the file and append the rule

Built-in rules live in `sdm/default_rules.yaml`. Append an entry at the end of the list:

```yaml
  - name: credit_card
    pattern: '\b(?:4\d{12}(?:\d{3})?|5[1-5]\d{14}|3[47]\d{13})\b'
    replacement: '[REDACTED_CARD]'
    priority: 80
    enabled: true
    description: Visa, Mastercard and American Express card numbers
```

Field rules that the loader enforces (`sdm/rules.py`):

* `name` must be unique. A user rule with the same name replaces the built-in one, which is
  how people override a shipped pattern.
* `pattern`, `replacement` and `name` are required. Everything else has a default:
  `priority` 50, `enabled` true, `description` empty.
* Unknown fields are rejected on purpose. A typo such as `priorty:` fails loudly instead of
  silently falling back to the default.
* Patterns are compiled with `re.MULTILINE`. Use a raw-looking single-quoted YAML string so
  backslashes survive: `'\bEMP-\d{6}\b'`, not `"\bEMP-\d{6}\b"`.
* Any value that contains `:` or `#` must be quoted, otherwise YAML parses it as a mapping
  or as a comment. This bites `description` fields constantly.

### 2. Choose a priority that reflects specificity

`priority` decides which rule wins when two patterns match overlapping text. Higher wins;
ties go to the leftmost match, then to the longest one. The shipped range is 50 to 100:

| Range | Use it for |
| --- | --- |
| 90-100 | Full credential blocks and tokens, where a partial mask leaks the secret |
| 80-89 | Structured identifiers that a broader rule might swallow |
| 60-79 | Contextual identifiers such as account or employee numbers |
| 50-59 | Generic shapes such as e-mail addresses and IPv4 addresses |

A card number rule sitting at 50 would lose to nothing, but an API-key rule at 50 would
lose to the generic `api_key` rule, so check the table in `README.md` before picking a
number. Duplicate priorities are allowed; the tie-break makes the result deterministic.

### 3. Validate the rule set

```console
$ python -m sdm config --validate
OK: 10 rule(s) loaded, 10 enabled
$ python -m sdm config --format yaml | tail -20
```

`sdm config --validate` catches syntax errors, unknown fields, duplicate names and patterns
that do not compile. `sdm config --format table` shows the merged set with priorities, which
is the quickest way to spot a rule that is shadowed by another one.

### 4. Prove the rule fires, and prove it does not over-fire

Add a test to `tests/test_engine.py`. Assert both directions: the value is masked, and a
near miss is left untouched. `mask_text(text, rules)` and `find_hits(text, rules)` live in
`sdm.engine`; the `builtin_rules` fixture defined in that test module hands you the shipped
rule set, so a rule you just appended to the YAML is already active in the test:

```python
def test_credit_card_is_masked(self, builtin_rules):
    result = mask_text("card 4111111111111111 on file", builtin_rules)
    assert result == "card [REDACTED_CARD] on file"


def test_credit_card_ignores_short_numbers(self, builtin_rules):
    text = "order 411111111111 expired"
    assert mask_text(text, builtin_rules) == text
```

Then run the suite:

```console
$ python -m pytest -q tests/test_engine.py
```

### 5. Update the docs and the changelog

* Add the rule to the "Built-in rules" table in `README.md`, with its priority and one line
  describing what it matches.
* Add a line under `[Unreleased]` → `Added` in `CHANGELOG.md`.
* If the rule changes how an existing example behaves, fix the example.

### 6. Open the pull request

`git diff --stat` should show four files at most: the rule file, the test file, `README.md`
and `CHANGELOG.md`. Anything else means the change is larger than it looked, which is fine
as long as the description says why.

## Changing the engine or the CLI

`sdm/engine.py` resolves overlaps greedily over a single pass and never re-scans
replacement text. Both properties are load-bearing: the first keeps output predictable when
two rules could fire on the same span, the second keeps masking idempotent. A patch that
re-scans replacements needs a strong argument in the PR description, plus tests showing the
new behaviour is still idempotent.

The CLI layer (`sdm/cli.py`) owns argument parsing and file I/O. Formatting of the hits
report is part of the interface: scripts parse it, so changing column order or wording is a
breaking change and belongs in `CHANGELOG.md` under `Changed`.

New public functions need type annotations. `from __future__ import annotations` is already
at the top of every module, so use `list[str]` / `X | None` rather than `typing.List` /
`typing.Optional`; ruff's `UP` rules fail the build otherwise.

## Code style

The toolchain is not a suggestion, because CI runs exactly these commands:

| Command | What it enforces |
| --- | --- |
| `python -m ruff check .` | `E`, `F`, `W`, `I` (import order), `UP` (modern typing), `B` (bugbear) |
| `python -m flake8 sdm tests` | Style, max line length 100 except where `.flake8` relaxes it |
| `python -m mypy sdm` | Types, with `check_untyped_defs` on |
| `python -m black .` | Formatting, line length 100 |

Two conventions that linters cannot check:

* Comments explain *why* a line exists, not what it does. `# sort by priority so the
  greedy pass sees the strongest rule first` earns its place; `# loop over rules` does not.
* Docstrings are one line unless a caller genuinely needs the detail. The existing modules
  are the reference.

## Pull request checklist

Copy this into the PR body and tick it off:

```markdown
- [ ] `python -m pytest -q` passes locally
- [ ] `python -m ruff check .` passes
- [ ] `python -m flake8 sdm tests` passes
- [ ] `python -m mypy sdm` passes
- [ ] New behaviour has a test that fails without the patch
- [ ] `README.md` and `CHANGELOG.md` are updated when behaviour or rules changed
```

Commit messages follow the usual `type: summary` shape — `rule: add credit card rule`,
`fix: keep quotes around quoted passwords`, `docs: explain priority ranges`. Squash noise
commits before asking for review; a reviewer should be able to read the history.

## Reporting bugs

Open an issue with `.github/ISSUE_TEMPLATE/bug_report.yml`. The two things that make a
report actionable are the exact input that was not masked (or was masked wrongly) and the
output of `python -m sdm config --validate`. Redact anything live in the sample before
pasting it.

Security problems should not be filed as issues. `SECURITY.md` describes the private
reporting route and what does and does not count as a vulnerability here.

## License

By contributing you agree that your work is released under the MIT license that covers this
project.
