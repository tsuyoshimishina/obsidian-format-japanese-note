"""Tests for exclusion zone detection."""

import pytest

from format_japanese.exclusion import ExclusionZoneCollector, merge_zones, ExclusionZone
from format_japanese.rules import byte_offsets_to_char_offsets


@pytest.fixture
def collector():
    return ExclusionZoneCollector()


def _text_at(source: str, byte_range: tuple[int, int]) -> str:
    """Extract text from source using byte offsets."""
    b = source.encode("utf-8")
    return b[byte_range[0] : byte_range[1]].decode("utf-8")


class TestBlockExclusions:
    def test_fenced_code_block(self, collector):
        src = "before\n```python\ncode()\n```\nafter"
        zones = collector.collect(src.encode("utf-8"))
        # The code block should be excluded
        excluded_text = _text_at(src, zones[0])
        assert "```python" in excluded_text
        assert "code()" in excluded_text

    def test_yaml_frontmatter(self, collector):
        src = "---\ntitle: test\ntags: [a]\n---\nbody text"
        zones = collector.collect(src.encode("utf-8"))
        excluded_text = _text_at(src, zones[0])
        assert "title: test" in excluded_text

    def test_no_exclusion_in_plain_text(self, collector):
        src = "plain text without special syntax"
        zones = collector.collect(src.encode("utf-8"))
        assert zones == []


class TestInlineExclusions:
    def test_code_span(self, collector):
        src = "text `inline code` more"
        zones = collector.collect(src.encode("utf-8"))
        assert any(_text_at(src, z) == "`inline code`" for z in zones)

    def test_uri_autolink(self, collector):
        src = "see <https://example.com> here"
        zones = collector.collect(src.encode("utf-8"))
        assert any("https://example.com" in _text_at(src, z) for z in zones)

    def test_latex_inline(self, collector):
        src = "formula $E = mc^2$ here"
        zones = collector.collect(src.encode("utf-8"))
        assert any("$E = mc^2$" in _text_at(src, z) for z in zones)

    def test_latex_display(self, collector):
        src = "block:\n$$\nx = 1\n$$\nend"
        zones = collector.collect(src.encode("utf-8"))
        assert any("$$" in _text_at(src, z) for z in zones)

    def test_inline_link_url_excluded(self, collector):
        src = "click [here](https://example.com) now"
        zones = collector.collect(src.encode("utf-8"))
        # URL portion should be excluded
        all_excluded = "".join(_text_at(src, z) for z in zones)
        assert "https://example.com" in all_excluded

    def test_inline_link_text_not_excluded(self, collector):
        src = "click [link text](https://example.com) now"
        zones = collector.collect(src.encode("utf-8"))
        # 'link text' should NOT appear in exclusion zones
        all_excluded = "".join(_text_at(src, z) for z in zones)
        assert "link text" not in all_excluded


class TestRegexExclusions:
    def test_wikilink(self, collector):
        src = "see [[My Note]] here"
        zones = collector.collect(src.encode("utf-8"))
        assert any(_text_at(src, z) == "[[My Note]]" for z in zones)

    def test_embed_wikilink(self, collector):
        src = "embed ![[image.png]] here"
        zones = collector.collect(src.encode("utf-8"))
        assert any(_text_at(src, z) == "![[image.png]]" for z in zones)

    def test_arxiv_id(self, collector):
        src = "paper arXiv:2601.04090 is good"
        zones = collector.collect(src.encode("utf-8"))
        assert any(_text_at(src, z) == "arXiv:2601.04090" for z in zones)

    def test_bare_url(self, collector):
        src = "visit https://example.com/path for info"
        zones = collector.collect(src.encode("utf-8"))
        assert any("https://example.com/path" in _text_at(src, z) for z in zones)


class TestEmphasisRanges:
    def test_strong_emphasis_detected(self, collector):
        src = "text **bold** more"
        _, emphasis = collector.collect_with_emphasis(src.encode("utf-8"))
        assert len(emphasis) >= 1
        b = src.encode("utf-8")
        emph_text = b[emphasis[0][0] : emphasis[0][1]].decode("utf-8")
        assert emph_text == "**bold**"

    def test_emphasis_detected(self, collector):
        src = "text *italic* more"
        _, emphasis = collector.collect_with_emphasis(src.encode("utf-8"))
        assert len(emphasis) >= 1
        b = src.encode("utf-8")
        emph_text = b[emphasis[0][0] : emphasis[0][1]].decode("utf-8")
        assert emph_text == "*italic*"


class TestMergeZones:
    def test_non_overlapping(self):
        zones = [
            ExclusionZone(10, 20, "a"),
            ExclusionZone(0, 5, "b"),
        ]
        assert merge_zones(zones) == [(0, 5), (10, 20)]

    def test_overlapping(self):
        zones = [
            ExclusionZone(0, 10, "a"),
            ExclusionZone(5, 15, "b"),
        ]
        assert merge_zones(zones) == [(0, 15)]

    def test_adjacent(self):
        zones = [
            ExclusionZone(0, 5, "a"),
            ExclusionZone(5, 10, "b"),
        ]
        assert merge_zones(zones) == [(0, 10)]

    def test_empty(self):
        assert merge_zones([]) == []

    def test_contained(self):
        zones = [
            ExclusionZone(0, 20, "a"),
            ExclusionZone(5, 10, "b"),
        ]
        assert merge_zones(zones) == [(0, 20)]


class TestMultipleExclusionTypes:
    def test_mixed_exclusions_in_one_line(self, collector):
        src = "text `code` and [[link]] more"
        zones = collector.collect(src.encode("utf-8"))
        all_excluded = "".join(_text_at(src, z) for z in zones)
        assert "`code`" in all_excluded
        assert "[[link]]" in all_excluded

    def test_empty_document(self, collector):
        zones = collector.collect(b"")
        assert zones == []


class TestByteToCharConversion:
    def test_ascii_only(self):
        src = b"hello world"
        ranges = [(0, 5)]
        assert byte_offsets_to_char_offsets(src, ranges) == [(0, 5)]

    def test_multibyte_chars(self):
        # Each Japanese char is 3 bytes in UTF-8
        src = "ab\u3042cd".encode("utf-8")  # 'ab' + hiragana 'a' + 'cd'
        # 'ab' = bytes 0-2, hiragana = bytes 2-5, 'cd' = bytes 5-7
        # char offsets: a=0, b=1, hiragana=2, c=3, d=4
        ranges = [(2, 5)]  # the hiragana character
        result = byte_offsets_to_char_offsets(src, ranges)
        assert result == [(2, 3)]

    def test_empty_ranges(self):
        assert byte_offsets_to_char_offsets(b"test", []) == []
