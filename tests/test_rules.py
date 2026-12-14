"""Tests for :mod:`sdm.rules`."""

from __future__ import annotations

import re
from dataclasses import FrozenInstanceError

import pytest

from sdm.rules import (
    DEFAULT_PRIORITY,
    Rule,
    RuleError,
    RuleValidationError,
    get_default_rules_path,
    load_default_rules,
    load_rules,
    merge_rules,
    parse_rules,
    sort_rules,
)

VALID_RULE = {
    "name": "email",
    "pattern": r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}",
    "replacement": "[REDACTED_EMAIL]",
    "priority": 60,
}


class TestRuleDataclass:
    def test_defaults(self):
        rule = Rule(name="x", pattern="a+", replacement="b")
        assert rule.priority == DEFAULT_PRIORITY == 50
        assert rule.enabled is True
        assert rule.description == ""

    def test_rule_is_immutable(self):
        rule = Rule(name="x", pattern="a+", replacement="b")
        with pytest.raises(FrozenInstanceError):
            rule.name = "y"  # type: ignore[misc]

    def test_empty_name_is_rejected(self):
        with pytest.raises(RuleValidationError):
            Rule(name="   ", pattern="a+", replacement="b")

    def test_empty_pattern_is_rejected(self):
        with pytest.raises(RuleValidationError):
            Rule(name="x", pattern="", replacement="b")

    def test_invalid_regex_is_rejected(self):
        with pytest.raises(RuleValidationError):
            Rule(name="x", pattern="(unclosed", replacement="b")

    def test_priority_must_be_an_integer(self):
        with pytest.raises(RuleValidationError):
            Rule(name="x", pattern="a", replacement="b", priority="high")  # type: ignore[arg-type]
        with pytest.raises(RuleValidationError):
            Rule(name="x", pattern="a", replacement="b", priority=False)  # type: ignore[arg-type]

    def test_to_dict_roundtrip(self):
        rule = Rule.from_dict(VALID_RULE)
        assert Rule.from_dict(rule.to_dict()) == rule
        assert rule.to_dict()["name"] == "email"


class TestRuleFromDict:
    def test_full_definition(self):
        rule = Rule.from_dict(VALID_RULE)
        assert rule.name == "email"
        assert rule.priority == 60
        assert rule.enabled is True
        assert re.compile(rule.pattern)

    def test_optional_fields_default(self):
        rule = Rule.from_dict({"name": "x", "pattern": "a", "replacement": "b"})
        assert rule.priority == DEFAULT_PRIORITY
        assert rule.enabled is True

    @pytest.mark.parametrize("missing", ["name", "pattern", "replacement"])
    def test_missing_required_field(self, missing):
        payload = dict(VALID_RULE)
        payload.pop(missing)
        with pytest.raises(RuleValidationError) as excinfo:
            Rule.from_dict(payload)
        assert missing in str(excinfo.value)

    def test_unknown_field_is_rejected(self):
        payload = dict(VALID_RULE, scope="file")
        with pytest.raises(RuleValidationError) as excinfo:
            Rule.from_dict(payload)
        assert "unknown field" in str(excinfo.value)

    def test_non_mapping_entry_is_rejected(self):
        with pytest.raises(RuleValidationError):
            Rule.from_dict("just a string", index=1)

    def test_enabled_accepts_boolean_like_strings(self):
        rule = Rule.from_dict(dict(VALID_RULE, enabled="false"))
        assert rule.enabled is False

    def test_invalid_enabled_string_is_rejected(self):
        with pytest.raises(RuleValidationError):
            Rule.from_dict(dict(VALID_RULE, enabled="maybe"))

    def test_priority_string_is_rejected(self):
        with pytest.raises(RuleValidationError):
            Rule.from_dict(dict(VALID_RULE, priority="60"))

    def test_invalid_pattern_is_rejected(self):
        with pytest.raises(RuleValidationError):
            Rule.from_dict(dict(VALID_RULE, pattern="*broken"))

    def test_error_message_mentions_rule_index(self):
        with pytest.raises(RuleValidationError) as excinfo:
            Rule.from_dict({"name": "broken"}, index=3)
        assert "#3" in str(excinfo.value)


class TestParseRules:
    def test_top_level_list_form(self):
        content = "- name: a\n  pattern: x\n  replacement: y\n"
        rules = parse_rules(content)
        assert [rule.name for rule in rules] == ["a"]

    def test_mapping_form_with_rules_key(self):
        content = "version: 1\nrules:\n  - name: a\n    pattern: x\n    replacement: y\n"
        rules = parse_rules(content)
        assert len(rules) == 1
        assert rules[0].replacement == "y"

    def test_empty_document_is_rejected(self):
        with pytest.raises(RuleError):
            parse_rules("")

    def test_mapping_without_rules_key_is_rejected(self):
        with pytest.raises(RuleError):
            parse_rules("version: 1\n")

    def test_rules_must_be_a_list(self):
        with pytest.raises(RuleError):
            parse_rules("rules: nope\n")

    def test_empty_rule_list_is_rejected(self):
        with pytest.raises(RuleError):
            parse_rules("rules: []\n")

    def test_duplicate_names_are_rejected(self):
        content = (
            "rules:\n"
            "  - name: dup\n    pattern: a\n    replacement: b\n"
            "  - name: DUP\n    pattern: c\n    replacement: d\n"
        )
        with pytest.raises(RuleError) as excinfo:
            parse_rules(content)
        assert "duplicate rule name" in str(excinfo.value)

    def test_invalid_yaml_is_rejected(self):
        with pytest.raises(RuleError) as excinfo:
            parse_rules("rules: [unclosed\n")
        assert "invalid YAML" in str(excinfo.value)


class TestLoadRulesFile:
    def test_loads_a_rule_file(self, tmp_path):
        path = tmp_path / "rules.yaml"
        path.write_text(
            "rules:\n  - name: a\n    pattern: x\n    replacement: y\n    priority: 10\n",
            encoding="utf-8",
        )
        rules = load_rules(path)
        assert len(rules) == 1
        assert rules[0].priority == 10

    def test_accepts_a_string_path(self, tmp_path):
        path = tmp_path / "rules.yaml"
        path.write_text("- name: a\n  pattern: x\n  replacement: y\n", encoding="utf-8")
        assert load_rules(str(path))[0].name == "a"

    def test_missing_file_raises(self, tmp_path):
        with pytest.raises(RuleError) as excinfo:
            load_rules(tmp_path / "nope.yaml")
        assert "not found" in str(excinfo.value)

    def test_error_message_contains_file_path(self, tmp_path):
        path = tmp_path / "bad.yaml"
        path.write_text("rules:\n  - name: a\n", encoding="utf-8")
        with pytest.raises(RuleError) as excinfo:
            load_rules(path)
        assert "bad.yaml" in str(excinfo.value)


class TestDefaultRules:
    def test_default_rule_file_exists(self):
        path = get_default_rules_path()
        assert path.is_file()
        assert path.name == "default_rules.yaml"

    def test_builtin_rule_set_is_not_empty(self):
        assert len(load_default_rules()) >= 5

    def test_builtin_patterns_compile(self):
        for rule in load_default_rules():
            re.compile(rule.pattern)

    def test_builtin_rule_names_are_unique(self):
        names = [rule.name for rule in load_default_rules()]
        assert len(names) == len(set(names))

    def test_builtin_rules_cover_required_categories(self):
        names = {rule.name for rule in load_default_rules()}
        assert {"api_key", "email", "ipv4", "jwt_token", "password_assignment"} <= names

    def test_builtin_rules_are_enabled_by_default(self):
        assert all(rule.enabled for rule in load_default_rules())


class TestMergeRules:
    def test_custom_rule_overrides_builtin_in_place(self):
        base = [Rule("email", "a", "b", 60), Rule("ipv4", "c", "d", 50)]
        custom = [Rule("email", "a", "[X]", 99)]
        merged = merge_rules(base, custom)
        assert [rule.name for rule in merged] == ["email", "ipv4"]
        assert merged[0].replacement == "[X]"
        assert merged[0].priority == 99

    def test_custom_rule_is_appended(self):
        base = [Rule("email", "a", "b", 60)]
        custom = [Rule("extra", "x", "y", 70)]
        assert [rule.name for rule in merge_rules(base, custom)] == ["email", "extra"]

    def test_identical_pattern_and_replacement_are_deduplicated(self):
        base = [Rule("email", "a", "b")]
        custom = [Rule("alias", "a", "b"), Rule("new", "x", "y")]
        assert [rule.name for rule in merge_rules(base, custom)] == ["email", "new"]

    def test_disabling_a_builtin_rule_by_name(self):
        base = [Rule("email", "a", "b", 60)]
        custom = [Rule("email", "a", "b", 60, enabled=False)]
        merged = merge_rules(base, custom)
        assert len(merged) == 1
        assert merged[0].enabled is False

    def test_empty_inputs(self):
        assert merge_rules([], []) == []
        assert len(merge_rules([Rule("a", "x", "y")], [])) == 1


class TestSortRules:
    def test_sorted_by_descending_priority(self):
        rules = [Rule("b", "x", "y", 10), Rule("a", "x", "y", 90), Rule("c", "x", "y", 50)]
        assert [rule.name for rule in sort_rules(rules)] == ["a", "c", "b"]

    def test_ties_are_broken_by_name(self):
        rules = [Rule("zeta", "x", "y", 50), Rule("alpha", "x", "y", 50)]
        assert [rule.name for rule in sort_rules(rules)] == ["alpha", "zeta"]
