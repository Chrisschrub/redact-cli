# Security policy

## Supported versions

Fixes land on the latest release only. The project is at 0.1.0, so the CLI surface may still
change between minor versions.

## Reporting a vulnerability

Please do not open a public issue for a security problem.

Use GitHub's private reporting instead: open the **Security** tab of this repository and
click **Report a vulnerability**. That starts a private advisory that only the maintainers
can read. Useful things to include:

- the input you passed to `sdm` and what came back,
- the output of `sdm config --validate`, so the rule set is known,
- `sdm --version`.

## What counts as a vulnerability here

The tool runs locally over text you hand it, so the interesting failures are:

- a built-in pattern that misses something it clearly should match, letting a secret survive
  the mask,
- a pattern that matches too much and destroys the text around a secret,
- writing files outside the path given to `sdm file`, or executing anything from input.

Two things that are not vulnerabilities:

- a secret you happened to find in a log while using the tool. That belongs to whoever owns
  the log.
- a miss caused by a rule you turned off with `enabled: false`, or by a custom rule file that
  replaced a built-in rule of the same name.
