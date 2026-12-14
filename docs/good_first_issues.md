# Good first issues

Five issues that are genuinely small: each one touches at most four files, has a command
that proves it worked, and needs no understanding of the matching engine. The text below is
ready to paste into GitHub as an issue body — keep the title line as the issue title and
drop the rest in verbatim.

Read `CONTRIBUTING.md` first. It walks through the same rule-adding flow these issues
presume, including the priority table and the YAML quoting traps.

A note on priorities: the shipped built-in set currently tops out at 100 for
`private_key_block` and bottoms out at 50 for `ipv4`. Every rule you add shifts the rule
count printed by `sdm config --validate`, so the numbers below are the before-state; expect
them to move once other issues land.

---

## 1. Add a credit card rule

**Title:** `rule: mask credit card numbers`

**Labels:** `rule`, `good first issue`

**Background.** Logs and support tickets routinely contain a full card number, which is the
single most useful thing to redact before pasting. Visa, Mastercard and American Express
cover the overwhelming majority of what shows up in practice, and their prefixes plus an
Luhn-valid length are distinctive enough to match without a checksum implementation.

**Files.** `sdm/default_rules.yaml`, `tests/test_engine.py`, `README.md`, `CHANGELOG.md`.

**Pattern to start from.** Append this rule to the list in `sdm/default_rules.yaml`:

```yaml
  - name: credit_card
    pattern: '\b(?:4\d{12}(?:\d{3})?|5[1-5]\d{14}|3[47]\d{13})\b'
    replacement: '[REDACTED_CARD]'
    priority: 80
    enabled: true
    description: Visa, Mastercard and American Express card numbers
```

Priority 80 sits above `email` and `ipv4` (which should never match 16 digits) and below the
credential rules, so a card number embedded in an `api_key=` assignment still resolves to the
credential.

**Acceptance criteria.**

- `python -m sdm config --validate` prints `OK: 10 rule(s) loaded, 10 enabled` and exits 0.
- `echo 'card 4111111111111111 declined' | python -m sdm text` prints
  `card [REDACTED_CARD] declined`.
- `5500000000000004`, `378282246310005` and `4111111111111111` are all masked;
  `411111111111` (12 digits), `41111111111111111` (17 digits) and `order 1234 5678 9012`
  are left untouched.
- New tests in `tests/test_engine.py` cover the three issuers plus the three near misses, and
  `python -m pytest -q` passes.
- The "Built-in rules" table in `README.md` has a `credit_card | 80 | ...` row.

**Out of scope.** Luhn validation, spaces or dashes between digit groups, and Diners/JCB.
If you want those, open a follow-up issue rather than growing this one.

---

## 2. Add a GitHub token rule

**Title:** `rule: mask GitHub personal access tokens`

**Labels:** `rule`, `good first issue`

**Background.** GitHub tokens have fixed, well-documented prefixes (`ghp_` for classic
personal access tokens, `gho_`, `ghu_`, `ghs_`, `ghr_` for the other classic kinds, and
`github_pat_` for fine-grained tokens). A token pasted into a chat or a ticket is valid
until someone revokes it, so this is a high-value rule. The existing `sk_style_key` rule
deliberately covers only `sk-` shapes, so nothing catches these today.

**Files.** `sdm/default_rules.yaml`, `tests/test_engine.py`, `README.md`, `CHANGELOG.md`.

**Pattern to start from.**

```yaml
  - name: github_token
    pattern: '\b(?:gh[pousr]_[A-Za-z0-9]{36,255}|github_pat_[A-Za-z0-9_]{22,255})\b'
    replacement: '[REDACTED_GITHUB_TOKEN]'
    priority: 88
    enabled: true
    description: GitHub classic and fine-grained personal access tokens
```

Key the pattern on the prefix rather than an entropy heuristic. Enterprise server tokens
(`ghp_` with a different host) use the same format, which is why the rule is worth having
even for people who do not use github.com.

**Acceptance criteria.**

- `python -m sdm config --validate` exits 0 with one more rule than before.
- A 40-character `ghp_` token and a `github_pat_` token are both replaced by
  `[REDACTED_GITHUB_TOKEN]`; the text around them is unchanged.
- `ghp_short` and `github_token_is_not_a_prefix` are not masked.
- `echo 'token ghp_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa' | python -m sdm text` contains no
  part of the original token.
- Tests cover the five classic prefixes, one fine-grained token, and the two near misses;
  `python -m pytest -q` passes.
- `README.md` built-in rules table and `CHANGELOG.md` `[Unreleased]` → `Added` are updated.

**Out of scope.** Validating the token against the GitHub API, and masking OAuth client
secrets (different shape, needs its own rule).

---

## 3. Add a Slack token rule

**Title:** `rule: mask Slack bot and user tokens`

**Labels:** `rule`, `good first issue`

**Background.** Slack tokens start with a fixed family prefix (`xoxb-` bot, `xoxp-` user,
`xoxa-`, `xoxr-`, `xoxs-`) and are frequently committed to CI configs. They are long enough
that no generic rule catches them, and the `xox` prefix makes a false positive unlikely.

**Files.** `sdm/default_rules.yaml`, `tests/test_engine.py`, `README.md`, `CHANGELOG.md`.

**Pattern to start from.**

```yaml
  - name: slack_token
    pattern: '\bxox[abposr]-[A-Za-z0-9-]{10,250}\b'
    replacement: '[REDACTED_SLACK_TOKEN]'
    priority: 88
    enabled: true
    description: Slack bot, user and app tokens
```

Match the whole token including the internal dashes, otherwise a partial mask leaves the
usable half in the output.

**Acceptance criteria.**

- `xoxb-` and `xoxp-` tokens are replaced by `[REDACTED_SLACK_TOKEN]`.
- `xoxz-...` (not a real family) and the bare word `xoxb` are not masked.
- A token that sits inside a quoted YAML value
  (`slack_token: "xoxb-1234-5678-abcdefghij"`) is masked without touching the quotes.
- `python -m pytest -q` passes, and the new tests fail if the rule is removed from the
  built-in file.
- `README.md` and `CHANGELOG.md` updated as in the other rule issues.

**Out of scope.** Slack incoming webhook URLs (`https://hooks.slack.com/services/...`).
Those are URL shaped and deserve a separate rule with its own tests.

---

## 4. Add CLI smoke tests

**Title:** `test: cover the click commands with CliRunner`

**Labels:** `testing`, `good first issue`

**Background.** `tests/test_engine.py` and `tests/test_rules.py` cover the engine and the
loader. Nothing exercises `sdm/cli.py`, so a change to argument names, exit codes or the
`config --validate` summary can break users without turning the suite red. The CLI is
already thin enough that a handful of smoke tests give real coverage.

**Files.** new `tests/test_cli.py`, optionally `pyproject.toml` if coverage config is added.

**Shape of the tests.** Use `click.testing.CliRunner`, which ships with click and needs no
extra dependency:

```python
from __future__ import annotations

from click.testing import CliRunner

from sdm.cli import cli


def test_text_masks_stdin():
    result = CliRunner().invoke(cli, ["text"], input="mail bob@example.com\n")
    assert result.exit_code == 0
    assert "bob@example.com" not in result.output
    assert "[REDACTED_EMAIL]" in result.output
```

Cover at least: `text` masking stdin, `text --dry-run` reporting hits without masking,
`config --validate` on the built-in set, `file` writing a `.redacted` copy into a `tmp_path`,
and `file` refusing to overwrite an existing output without `--force` (exit code 1).

**Acceptance criteria.**

- `python -m pytest -q` reports the previous count plus the number of tests you added, with
  no failures.
- `python -m pytest -q tests/test_cli.py` passes on its own, without relying on fixtures
  defined in the other test modules.
- Every assertion checks behaviour a user could observe (stdout text, exit code, files on
  disk), not private helpers.
- No new runtime dependencies: `click.testing` is part of click, which is already a
  dependency.
- `python -m ruff check .`, `python -m flake8 sdm tests` and `python -m mypy sdm` stay clean.

**Out of scope.** Coverage thresholds and CI reporting. Add the tests first; wiring up
coverage is a separate decision.

---

## 5. Document why a value was not masked

**Title:** `docs: add a troubleshooting section for missed values`

**Labels:** `documentation`, `good first issue`

**Background.** The most common support question is "I ran `sdm text` and my secret is
still there". The usual causes are a rule that was overridden because it shares a name with
a built-in one, a pattern that needs a `--rules` file the user forgot to pass, or a value
that legitimately matches no rule. None of this is written down, so every report costs a
round trip.

**Files.** `README.md` (new `## Troubleshooting` section between "Exit codes" and
"Development"), and `CONTRIBUTING.md` if a cross-reference helps.

**What the section must answer**, each with the exact command to run:

1. Which rules are actually active — `python -m sdm config --validate` for the count,
   `python -m sdm config --format table` for the list, and how to spot a rule whose name
   collides with a built-in one (the user rule wins).
2. Whether the pattern matches at all — `python -m sdm text --dry-run` shows the hit
   offsets, and no output means no rule fired.
3. Why two rules fight over one span — one worked example of priority resolution using two
   existing rules, e.g. `password_quoted` (91) beating `password_assignment` (90) on
   `password="two words"`.
4. What to do when the value genuinely has no rule — point at `CONTRIBUTING.md` →
   "Adding a rule" and the rule request issue template.

**Acceptance criteria.**

- The new section is reachable from the README table of contents or the surrounding headings,
  and every command in it has been run and produces the output shown.
- The priority example uses rules that exist in `sdm/default_rules.yaml`, with the real
  priorities.
- No screenshot-only content; terminal snippets are copy-pasteable blocks.
- `python -m sdm config --validate` still reports 9 rules — this issue must not change
  behaviour, only documentation.
- `CHANGELOG.md` gets a `docs:` line under `[Unreleased]` → `Changed` or `Added`.
