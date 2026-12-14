---
AIGC:
    Label: "1"
    ContentProducer: 001191440300708461136T1XGW3
    ProduceID: 70d0eec291cfd25c30a819b83a40e220_4fced38ef78211f1aa13525400ffa3eb
    ReservedCode1: 5+GFKzEh1OEgIhmwD2swruEHfU5wVCSpajSdHoscB1av93lGK58uLvfm6JIBiUu77hKuy2Yo6bigclT7Kqiw+93h4s6uZes7ROtXzyBvnk0qVFyLTlFfclnM2S9mEI0IgUWeGk3NIKuLbT8h/7P5g1tc6hQL4IS1ytrWlNYRT4kNkSDz8juEMu9zrQU=
    ContentPropagator: 001191440300708461136T1XGW3
    PropagateID: 70d0eec291cfd25c30a819b83a40e220_4fced38ef78211f1aa13525400ffa3eb
    ReservedCode2: 5+GFKzEh1OEgIhmwD2swruEHfU5wVCSpajSdHoscB1av93lGK58uLvfm6JIBiUu77hKuy2Yo6bigclT7Kqiw+93h4s6uZes7ROtXzyBvnk0qVFyLTlFfclnM2S9mEI0IgUWeGk3NIKuLbT8h/7P5g1tc6hQL4IS1ytrWlNYRT4kNkSDz8juEMu9zrQU=
---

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
*（内容由AI生成，仅供参考）*
