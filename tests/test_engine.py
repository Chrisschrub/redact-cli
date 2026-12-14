"""Tests for :mod:`sdm.engine`."""

from __future__ import annotations

import pytest

from sdm.engine import Hit, MaskingEngine, find_hits, mask, mask_text
from sdm.rules import Rule, load_default_rules

EMAIL_PATTERN = r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}"


def make_rule(name, pattern, replacement, priority=50, enabled=True):
    """Small helper to keep the test bodies focused on behaviour."""
    return Rule(
        name=name,
        pattern=pattern,
        replacement=replacement,
        priority=priority,
        enabled=enabled,
    )


EMAIL_RULE = make_rule("email", EMAIL_PATTERN, "[REDACTED_EMAIL]", 60)


class TestBasicMasking:
    def test_empty_string_stays_empty(self):
        result = mask("", [EMAIL_RULE])
        assert result.text == ""
        assert result.hits == []
        assert result.changed is False
        assert result.hit_count == 0

    def test_no_match_returns_input_unchanged(self):
        text = "nothing sensitive on this line"
        result = mask(text, [EMAIL_RULE])
        assert result.text == text
        assert result.hits == []

    def test_single_match_is_replaced(self):
        result = mask("contact me at bob@example.com please", [EMAIL_RULE])
        assert result.text == "contact me at [REDACTED_EMAIL] please"
        assert result.hit_count == 1
        hit = result.hits[0]
        assert hit.rule == "email"
        assert hit.original == "bob@example.com"
        assert hit.replacement == "[REDACTED_EMAIL]"
        assert (hit.start, hit.end) == (14, 29)

    def test_multiple_matches_are_all_replaced(self):
        result = mask("a@x.com and b@y.org", [EMAIL_RULE])
        assert result.text == "[REDACTED_EMAIL] and [REDACTED_EMAIL]"
        assert result.hit_count == 2

    def test_hits_are_ordered_by_position(self):
        text = "first a@x.com then b@y.org and c@z.net"
        starts = [hit.start for hit in mask(text, [EMAIL_RULE]).hits]
        assert starts == sorted(starts)

    def test_multiline_text_is_handled(self):
        text = "line 1 alice@example.com\nline 2 bob@example.com\n"
        result = mask(text, [EMAIL_RULE])
        assert result.text == "line 1 [REDACTED_EMAIL]\nline 2 [REDACTED_EMAIL]\n"
        assert result.hit_count == 2

    def test_mask_text_helper(self):
        assert mask_text("x@y.io", [EMAIL_RULE]) == "[REDACTED_EMAIL]"

    def test_empty_rule_list_is_a_noop(self):
        assert mask("a@b.com", []).text == "a@b.com"

    def test_disabled_rule_is_ignored(self):
        disabled = make_rule("email", EMAIL_PATTERN, "[X]", 60, enabled=False)
        assert mask("a@b.com", [disabled]).text == "a@b.com"

    def test_non_string_text_raises_type_error(self):
        with pytest.raises(TypeError):
            mask(None, [EMAIL_RULE])  # type: ignore[arg-type]


class TestReplacementTemplates:
    def test_replacement_can_reuse_capture_groups(self):
        rule = make_rule("pwd", r"(password)(=)(\w+)", r"\1\2***", 80)
        assert mask("password=hunter2", [rule]).text == "password=***"

    def test_plain_replacement_is_used_literally(self):
        rule = make_rule("raw", r"secret-\d+", "***", 50)
        assert mask("value secret-42 here", [rule]).text == "value *** here"

    def test_replacement_text_is_not_rescanned(self):
        ip_rule = make_rule("ipv4", r"\b\d{1,3}(?:\.\d{1,3}){3}\b", "[REDACTED_IP]", 50)
        inject_rule = make_rule("inject", r"PLACEHOLDER", "10.0.0.1", 90)
        result = mask("host=PLACEHOLDER", [ip_rule, inject_rule])
        assert result.text == "host=10.0.0.1"


class TestPriority:
    def test_higher_priority_wins_on_overlap(self):
        high = make_rule("specific", r"alice@example\.com", "<SPECIFIC>", 90)
        low = make_rule("generic", r"[a-z]+@[a-z.]+", "<GENERIC>", 10)
        assert mask("alice@example.com", [low, high]).text == "<SPECIFIC>"

    def test_rule_order_does_not_affect_priority(self):
        high = make_rule("specific", r"alice@example\.com", "<SPECIFIC>", 90)
        low = make_rule("generic", r"[a-z]+@[a-z.]+", "<GENERIC>", 10)
        assert mask("alice@example.com", [high, low]).text == "<SPECIFIC>"

    def test_lower_priority_rule_still_matches_elsewhere(self):
        high = make_rule("high", r"alice@example\.com", "<HIGH>", 90)
        low = make_rule("low", r"[a-z]+@[a-z.]+", "<LOW>", 10)
        text = "alice@example.com bob@example.com"
        assert mask(text, [low, high]).text == "<HIGH> <LOW>"

    def test_equal_priority_prefers_the_longer_match(self):
        longer = make_rule("longer", r"abc-def-ghi", "<LONG>", 50)
        shorter = make_rule("shorter", r"abc-def", "<SHORT>", 50)
        assert mask("abc-def-ghi", [shorter, longer]).text == "<LONG>"

    def test_non_overlapping_rules_are_all_applied(self):
        first = make_rule("a", r"api_key", "<A>", 90)
        second = make_rule("b", r"password", "<B>", 10)
        assert mask("api_key and password", [first, second]).text == "<A> and <B>"


class TestDryRun:
    def test_dry_run_leaves_text_untouched(self):
        text = "mail: alice@example.com"
        result = mask(text, [EMAIL_RULE], dry_run=True)
        assert result.dry_run is True
        assert result.text == text
        assert result.changed is True
        assert result.hit_count == 1

    def test_dry_run_hits_describe_the_replacement(self):
        hit = mask("a@b.com", [EMAIL_RULE], dry_run=True).hits[0]
        assert isinstance(hit, Hit)
        assert (hit.start, hit.end) == (0, 7)
        assert hit.original == "a@b.com"
        assert hit.replacement == "[REDACTED_EMAIL]"
        assert hit.rule == "email"

    def test_dry_run_offsets_refer_to_the_original_text(self):
        text = "keep a@b.com and c@d.org"
        result = mask(text, [EMAIL_RULE], dry_run=True)
        for hit in result.hits:
            assert text[hit.start : hit.end] == hit.original

    def test_dry_run_on_clean_text_reports_nothing(self):
        result = mask("nothing here", [EMAIL_RULE], dry_run=True)
        assert result.hits == []
        assert result.changed is False

    def test_find_hits_matches_mask_hits(self):
        text = "x@y.io, z@w.dev"
        assert find_hits(text, [EMAIL_RULE]) == mask(text, [EMAIL_RULE]).hits

    def test_hit_to_dict_is_serialisable(self):
        payload = mask("a@b.com", [EMAIL_RULE], dry_run=True).hits[0].to_dict()
        assert payload["rule"] == "email"
        assert payload["original"] == "a@b.com"


class TestMaskingEngine:
    def test_rules_are_sorted_and_disabled_rules_dropped(self):
        rules = [
            make_rule("low", "a", "b", 10),
            make_rule("off", "c", "d", 99, enabled=False),
            make_rule("high", "e", "f", 90),
        ]
        engine = MaskingEngine(rules)
        assert [rule.name for rule in engine.rules] == ["high", "low"]

    def test_scan_reports_hits_without_masking(self):
        engine = MaskingEngine([EMAIL_RULE])
        hits = engine.scan("alice@example.com")
        assert len(hits) == 1
        assert hits[0].original == "alice@example.com"

    def test_engine_can_mask_many_texts(self):
        engine = MaskingEngine([EMAIL_RULE])
        assert engine.mask("a@b.com").text == "[REDACTED_EMAIL]"
        assert engine.mask("c@d.com").text == "[REDACTED_EMAIL]"

    def test_engine_dry_run_keeps_text(self):
        engine = MaskingEngine([EMAIL_RULE])
        result = engine.mask("a@b.com", dry_run=True)
        assert result.text == "a@b.com"
        assert result.hit_count == 1


@pytest.fixture(scope="module")
def builtin_rules():
    return load_default_rules()


class TestBuiltinRulesIntegration:
    def test_covers_the_documented_categories(self, builtin_rules):
        names = {rule.name for rule in builtin_rules}
        assert {"api_key", "email", "ipv4", "jwt_token", "password_assignment"} <= names

    def test_api_key_is_masked(self, builtin_rules):
        text = 'api_key = "sk-live-0123456789abcdef"'
        result = mask_text(text, builtin_rules)
        assert "sk-live-0123456789abcdef" not in result
        assert "[REDACTED_API_KEY]" in result
        assert result.startswith("api_key = ")

    def test_email_is_masked(self, builtin_rules):
        assert mask_text("ping alice@example.com", builtin_rules) == "ping [REDACTED_EMAIL]"

    def test_ipv4_is_masked(self, builtin_rules):
        assert mask_text("host 192.168.1.20 is up", builtin_rules) == "host [REDACTED_IP] is up"

    def test_jwt_is_masked(self, builtin_rules):
        token = (
            "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0"
            ".dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U"
        )
        assert mask_text(token, builtin_rules) == "[REDACTED_JWT]"

    def test_bearer_token_is_masked(self, builtin_rules):
        text = "Authorization: Bearer abcdefghijklmnop1234"
        assert mask_text(text, builtin_rules) == "Authorization: Bearer [REDACTED_TOKEN]"

    def test_password_assignment_is_masked(self, builtin_rules):
        assert mask_text("password: hunter2secret", builtin_rules) == "password: [REDACTED]"

    def test_mixed_log_line(self, builtin_rules):
        text = "user=alice@example.com host=10.0.0.7 pwd=Sup3rS3cret"
        result = mask_text(text, builtin_rules)
        assert "alice@example.com" not in result
        assert "10.0.0.7" not in result
        assert "Sup3rS3cret" not in result


class TestRuleCoverageGaps:
    """Regression cover for the gaps reported after the first skeleton release."""

    def test_new_rules_are_registered(self, builtin_rules):
        names = {rule.name for rule in builtin_rules}
        assert {"sk_style_key", "password_quoted"} <= names

    def test_bare_sk_key_is_masked_without_any_label(self, builtin_rules):
        result = mask_text("token sk-abcdef1234567890abcdef here", builtin_rules)
        assert result == "token [REDACTED_API_KEY] here"

    def test_bare_sk_key_after_generic_key_label(self, builtin_rules):
        assert mask_text("key=sk-abcdef1234567890abcdef", builtin_rules) == "key=[REDACTED_API_KEY]"

    def test_sk_proj_and_sk_ant_prefixes(self, builtin_rules):
        result = mask_text(
            "a=sk-proj-QWERTYUIOP1234567890 b=sk-ant-api03-XYZ1234567890", builtin_rules
        )
        assert "QWERTYUIOP1234567890" not in result
        assert "XYZ1234567890" not in result
        assert result.count("[REDACTED_API_KEY]") == 2

    def test_upper_case_env_var_api_key(self, builtin_rules):
        result = mask_text("OPENAI_API_KEY=sk-abcdef1234567890abcdef", builtin_rules)
        assert result == "OPENAI_API_KEY=[REDACTED_API_KEY]"

    def test_upper_case_env_var_with_short_value(self, builtin_rules):
        result = mask_text("ANTHROPIC_API_KEY=xxx", builtin_rules)
        assert result == "ANTHROPIC_API_KEY=[REDACTED_API_KEY]"

    def test_http_header_style_api_key(self, builtin_rules):
        result = mask_text("x-api-key: abc123456789", builtin_rules)
        assert result == "x-api-key: [REDACTED_API_KEY]"

    def test_env_style_password_variable(self, builtin_rules):
        assert mask_text("DB_PASSWORD=hunter2", builtin_rules) == "DB_PASSWORD=[REDACTED]"

    def test_quoted_password_keeps_quotes(self, builtin_rules):
        assert mask_text('password="hunter2"', builtin_rules) == 'password="[REDACTED]"'

    def test_quoted_password_with_whitespace_is_masked(self, builtin_rules):
        assert mask_text('password="my secret pass"', builtin_rules) == "password=[REDACTED]"

    def test_ipv4_ignores_version_like_strings(self, builtin_rules):
        assert mask_text("app v1.2.3.4 build", builtin_rules) == "app v1.2.3.4 build"
        assert mask_text("rel 1.2.3.4.5 ok", builtin_rules) == "rel 1.2.3.4.5 ok"

    def test_ipv4_with_port_is_masked(self, builtin_rules):
        result = mask_text("connect 10.0.0.7:8080 now", builtin_rules)
        assert result == "connect [REDACTED_IP]:8080 now"

    def test_ipv4_out_of_range_octets_are_ignored(self, builtin_rules):
        text = "bad 999.1.1.1 and 256.1.1.1"
        assert mask_text(text, builtin_rules) == text

    def test_mixed_text_has_no_leftovers(self, builtin_rules):
        text = (
            "sk-abcdef1234567890abcdef OPENAI_API_KEY=sk-xyz1234567890 "
            "mail alice@example.com host 10.1.2.3 "
            "jwt eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0"
            ".dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U "
            "password: hunter2secret"
        )
        result = mask_text(text, builtin_rules)
        assert "sk-abcdef1234567890abcdef" not in result
        assert "sk-xyz1234567890" not in result
        assert "alice@example.com" not in result
        assert "10.1.2.3" not in result
        assert "hunter2secret" not in result
        assert "eyJhbGciOiJIUzI1NiJ9" not in result
        assert result.count("[REDACTED") == 6
