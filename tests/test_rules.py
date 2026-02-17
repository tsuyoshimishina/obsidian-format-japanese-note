"""Tests for formatting rules."""

import pytest

from format_japanese.exclusion import ExclusionZoneCollector
from format_japanese.rules import (
    apply_rule1_colon,
    apply_rule2_spacing,
    apply_rule3_parentheses,
    byte_offsets_to_char_offsets,
    _split_segments,
    _apply_to_segments,
)


@pytest.fixture
def collector():
    return ExclusionZoneCollector()


def _get_exclusions(collector, text: str) -> list[tuple[int, int]]:
    """Helper: collect exclusion zones and convert to char offsets."""
    source = text.encode("utf-8")
    byte_zones = collector.collect(source)
    return byte_offsets_to_char_offsets(source, byte_zones)


def _get_exclusions_with_emphasis(
    collector, text: str
) -> tuple[list[tuple[int, int]], list[tuple[int, int]]]:
    """Helper: collect exclusion + emphasis zones as char offsets."""
    source = text.encode("utf-8")
    byte_zones, byte_emph = collector.collect_with_emphasis(source)
    char_zones = byte_offsets_to_char_offsets(source, byte_zones)
    char_emph = byte_offsets_to_char_offsets(source, byte_emph)
    return char_zones, char_emph


# ---------------------------------------------------------------------------
# Segment helpers
# ---------------------------------------------------------------------------


class TestSplitSegments:
    def test_no_exclusions(self):
        segments = _split_segments("hello", [])
        assert segments == [("hello", False)]

    def test_with_exclusion(self):
        segments = _split_segments("ab[cd]ef", [(2, 6)])
        assert segments == [("ab", False), ("[cd]", True), ("ef", False)]

    def test_exclusion_at_start(self):
        segments = _split_segments("[ab]cd", [(0, 4)])
        assert segments == [("[ab]", True), ("cd", False)]


# ---------------------------------------------------------------------------
# Rule 3: Parentheses
# ---------------------------------------------------------------------------


class TestRule3Parentheses:
    def test_basic_conversion(self, collector):
        text = "\u30c6\u30b9\u30c8(test)"
        zones = _get_exclusions(collector, text)
        result = apply_rule3_parentheses(text, zones)
        assert result == "\u30c6\u30b9\u30c8\uff08test\uff09"

    def test_already_fullwidth(self, collector):
        text = "\u30c6\u30b9\u30c8\uff08test\uff09"
        zones = _get_exclusions(collector, text)
        result = apply_rule3_parentheses(text, zones)
        assert result == text

    def test_inside_code_span(self, collector):
        text = "`foo()`"
        zones = _get_exclusions(collector, text)
        result = apply_rule3_parentheses(text, zones)
        assert result == "`foo()`"

    def test_inside_fenced_code_block(self, collector):
        text = "before\n```\nfoo()\n```\nafter"
        zones = _get_exclusions(collector, text)
        result = apply_rule3_parentheses(text, zones)
        assert "foo()" in result

    def test_markdown_link_preserved(self, collector):
        text = "[click](https://example.com)"
        zones = _get_exclusions(collector, text)
        result = apply_rule3_parentheses(text, zones)
        assert "(https://example.com)" in result

    def test_inside_wikilink(self, collector):
        text = "see [[Note (draft)]]"
        zones = _get_exclusions(collector, text)
        result = apply_rule3_parentheses(text, zones)
        assert "[[Note (draft)]]" in result

    def test_inside_url(self, collector):
        text = "https://example.com/(path)"
        zones = _get_exclusions(collector, text)
        result = apply_rule3_parentheses(text, zones)
        assert "/(path)" in result

    def test_empty_parentheses(self, collector):
        text = "\u30c6\u30b9\u30c8()"
        zones = _get_exclusions(collector, text)
        result = apply_rule3_parentheses(text, zones)
        assert result == "\u30c6\u30b9\u30c8\uff08\uff09"

    def test_nested_parentheses(self, collector):
        text = "\u30c6\u30b9\u30c8(foo(bar))"
        zones = _get_exclusions(collector, text)
        result = apply_rule3_parentheses(text, zones)
        assert result == "\u30c6\u30b9\u30c8\uff08foo\uff08bar\uff09\uff09"


# ---------------------------------------------------------------------------
# Rule 2: Spacing
# ---------------------------------------------------------------------------


class TestRule2Spacing:
    def test_ascii_to_japanese(self, collector):
        text = "test\u30c6\u30b9\u30c8"
        zones = _get_exclusions(collector, text)
        result = apply_rule2_spacing(text, zones)
        assert result == "test \u30c6\u30b9\u30c8"

    def test_japanese_to_ascii(self, collector):
        text = "\u30c6\u30b9\u30c8test"
        zones = _get_exclusions(collector, text)
        result = apply_rule2_spacing(text, zones)
        assert result == "\u30c6\u30b9\u30c8 test"

    def test_number_to_japanese(self, collector):
        text = "123\u30c6\u30b9\u30c8"
        zones = _get_exclusions(collector, text)
        result = apply_rule2_spacing(text, zones)
        assert result == "123 \u30c6\u30b9\u30c8"

    def test_already_spaced(self, collector):
        text = "test \u30c6\u30b9\u30c8"
        zones = _get_exclusions(collector, text)
        result = apply_rule2_spacing(text, zones)
        assert result == "test \u30c6\u30b9\u30c8"

    def test_inside_code_span(self, collector):
        text = "`test\u30c6\u30b9\u30c8`"
        zones = _get_exclusions(collector, text)
        result = apply_rule2_spacing(text, zones)
        assert result == "`test\u30c6\u30b9\u30c8`"

    def test_no_space_before_fullwidth_paren(self, collector):
        text = "\uff08VGGT\uff09\u3068"
        zones = _get_exclusions(collector, text)
        result = apply_rule2_spacing(text, zones)
        # No space between ） and と
        assert "\uff09\u3068" in result

    def test_tag_no_space(self, collector):
        text = "#3d-reconstruction"
        zones = _get_exclusions(collector, text)
        result = apply_rule2_spacing(text, zones)
        assert result == "#3d-reconstruction"

    def test_multiple_boundaries(self, collector):
        text = "AAA\u30c6\u30b9\u30c8BBB\u30c6\u30b9\u30c8"
        zones = _get_exclusions(collector, text)
        result = apply_rule2_spacing(text, zones)
        assert result == "AAA \u30c6\u30b9\u30c8 BBB \u30c6\u30b9\u30c8"

    def test_inside_fenced_code_block(self, collector):
        text = "before\n```\ntest\u30c6\u30b9\u30c8\n```\nafter"
        zones = _get_exclusions(collector, text)
        result = apply_rule2_spacing(text, zones)
        assert "test\u30c6\u30b9\u30c8" in result

    def test_katakana_boundary(self, collector):
        text = "test\u30ab\u30bf\u30ab\u30ca"
        zones = _get_exclusions(collector, text)
        result = apply_rule2_spacing(text, zones)
        assert result == "test \u30ab\u30bf\u30ab\u30ca"

    def test_kanji_boundary(self, collector):
        text = "test\u6f22\u5b57"
        zones = _get_exclusions(collector, text)
        result = apply_rule2_spacing(text, zones)
        assert result == "test \u6f22\u5b57"


class TestRule2EmphasisSpacing:
    def test_emphasis_spacing(self, collector):
        text = "\u3053\u308c\u306f**\u5f37\u8abf**\u3067\u3059"
        zones, emph = _get_exclusions_with_emphasis(collector, text)
        result = apply_rule2_spacing(text, zones, emph)
        assert result == "\u3053\u308c\u306f **\u5f37\u8abf** \u3067\u3059"

    def test_emphasis_at_line_start(self, collector):
        text = "**\u884c\u982d\u306f\u9664\u5916**"
        zones, emph = _get_exclusions_with_emphasis(collector, text)
        result = apply_rule2_spacing(text, zones, emph)
        assert result == "**\u884c\u982d\u306f\u9664\u5916**"

    def test_emphasis_already_spaced(self, collector):
        text = "\u30c6\u30b9\u30c8 **bold** \u30c6\u30b9\u30c8"
        zones, emph = _get_exclusions_with_emphasis(collector, text)
        result = apply_rule2_spacing(text, zones, emph)
        assert result == "\u30c6\u30b9\u30c8 **bold** \u30c6\u30b9\u30c8"


# ---------------------------------------------------------------------------
# Rule 1: Colon
# ---------------------------------------------------------------------------


class TestRule1Colon:
    def test_basic_conversion(self, collector):
        text = "\u30c6\u30b9\u30c8:\u30c6\u30b9\u30c8"
        zones = _get_exclusions(collector, text)
        result = apply_rule1_colon(text, zones)
        assert result == "\u30c6\u30b9\u30c8\uff1a\u30c6\u30b9\u30c8"

    def test_url_scheme_preserved(self, collector):
        text = "see https://example.com"
        zones = _get_exclusions(collector, text)
        result = apply_rule1_colon(text, zones)
        assert "https://" in result

    def test_arxiv_preserved(self, collector):
        text = "paper arXiv:2601.04090"
        zones = _get_exclusions(collector, text)
        result = apply_rule1_colon(text, zones)
        assert "arXiv:2601.04090" in result

    def test_inside_code_span(self, collector):
        text = "`key: value`"
        zones = _get_exclusions(collector, text)
        result = apply_rule1_colon(text, zones)
        assert result == "`key: value`"

    def test_colon_before_url(self, collector):
        text = "\u53c2\u8003:https://example.com"
        zones = _get_exclusions(collector, text)
        result = apply_rule1_colon(text, zones)
        # Colon should be converted, and space inserted before URL
        assert "\u53c2\u8003\uff1a" in result

    def test_colon_before_wikilink(self, collector):
        text = "\u53c2\u8003:[[Note]]"
        zones = _get_exclusions(collector, text)
        result = apply_rule1_colon(text, zones)
        assert "\u53c2\u8003\uff1a" in result

    def test_inside_fenced_code_block(self, collector):
        text = "before\n```\nkey: value\n```\nafter"
        zones = _get_exclusions(collector, text)
        result = apply_rule1_colon(text, zones)
        assert "key: value" in result

    def test_yaml_frontmatter_preserved(self, collector):
        text = "---\ntitle: test\ntags: [a]\n---\nbody:"
        zones = _get_exclusions(collector, text)
        result = apply_rule1_colon(text, zones)
        # Frontmatter should be preserved
        assert "title: test" in result
        # Body colon should be converted
        assert "body\uff1a" in result
