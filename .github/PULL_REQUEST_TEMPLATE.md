## What this changes

<!-- One or two sentences. Link the issue with "Fixes #123" when there is one. -->

## Why

<!-- The problem behind the patch. If the change is a new rule, say which values it covers. -->

## How it was tested

<!-- Commands you ran. Paste the pytest summary line, not just "tests pass". -->

```console
$ python -m pytest -q
```

## Checklist

- [ ] `python -m pytest -q` passes locally
- [ ] `python -m ruff check .` passes
- [ ] `python -m flake8 sdm tests` passes
- [ ] `python -m mypy sdm` passes
- [ ] New behaviour has a test that fails without the patch
- [ ] `README.md` updated when rules or output format changed
- [ ] `CHANGELOG.md` updated under `[Unreleased]`

## Breaking changes

<!-- Output format, exit codes and rule names are part of the interface. Say "none" if so. -->

None.

## Additional context

<!-- Screenshots, alternative designs you rejected, follow-up work you deliberately left out. -->
