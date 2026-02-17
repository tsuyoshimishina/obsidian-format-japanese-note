"""Exclusion zone detection using tree-sitter and regex."""

from __future__ import annotations

import re
from dataclasses import dataclass

import tree_sitter_markdown as tsmd
from tree_sitter import Language, Node, Parser, Range


@dataclass(frozen=True)
class ExclusionZone:
    """A byte range that should be excluded from formatting."""

    start: int
    end: int
    kind: str


# Block-level node types to exclude entirely
BLOCK_EXCLUSION_TYPES: set[str] = {
    "fenced_code_block",
    "minus_metadata",
}

# Inline-level node types to exclude entirely
INLINE_EXCLUSION_TYPES: set[str] = {
    "code_span",
    "uri_autolink",
    "latex_block",
}

# Regex patterns for syntax not covered by tree-sitter default extensions
WIKILINK_RE = re.compile(r"\!?\[\[[^\]]*\]\]")
ARXIV_RE = re.compile(r"arXiv:\d+\.\d+")
BARE_URL_RE = re.compile(r"https?://(?:[^\s()\[\]>]|\([^\s()]*\))+")


class ExclusionZoneCollector:
    """Collect exclusion zones from markdown content using tree-sitter and regex."""

    def __init__(self) -> None:
        self._block_language = Language(tsmd.language())
        self._inline_language = Language(tsmd.inline_language())
        self._block_parser = Parser(self._block_language)

    def collect(self, source: bytes) -> list[tuple[int, int]]:
        """
        Collect all exclusion zones from markdown source.

        Args:
            source: UTF-8 encoded markdown content.

        Returns:
            Sorted, merged list of (start_byte, end_byte) tuples.
        """
        zones: list[ExclusionZone] = []

        block_zones, inline_ranges = self._collect_block_zones(source)
        zones.extend(block_zones)

        if inline_ranges:
            zones.extend(self._collect_inline_zones(source, inline_ranges))

        zones.extend(self._collect_regex_zones(source))

        return merge_zones(zones)

    def collect_with_emphasis(
        self, source: bytes
    ) -> tuple[list[tuple[int, int]], list[tuple[int, int]]]:
        """
        Collect exclusion zones and emphasis node ranges.

        Returns:
            Tuple of (exclusion_ranges, emphasis_ranges) as byte offsets.
        """
        zones: list[ExclusionZone] = []
        emphasis_ranges: list[tuple[int, int]] = []

        block_zones, inline_ranges = self._collect_block_zones(source)
        zones.extend(block_zones)

        if inline_ranges:
            inline_zones, emph = self._collect_inline_zones_with_emphasis(
                source, inline_ranges
            )
            zones.extend(inline_zones)
            emphasis_ranges = emph

        zones.extend(self._collect_regex_zones(source))

        return merge_zones(zones), emphasis_ranges

    # -- internal helpers --------------------------------------------------

    def _collect_block_zones(
        self, source: bytes
    ) -> tuple[list[ExclusionZone], list[Range]]:
        """Parse block grammar, collect block exclusions and inline ranges."""
        block_tree = self._block_parser.parse(source)
        zones: list[ExclusionZone] = []
        inline_ranges: list[Range] = []

        _walk_block(block_tree.root_node, zones, inline_ranges)
        return zones, inline_ranges

    def _collect_inline_zones(
        self, source: bytes, inline_ranges: list[Range]
    ) -> list[ExclusionZone]:
        """Parse inline grammar and collect inline exclusions."""
        inline_parser = Parser(self._inline_language, included_ranges=inline_ranges)
        inline_tree = inline_parser.parse(source)
        zones: list[ExclusionZone] = []
        _walk_inline(inline_tree.root_node, zones)
        return zones

    def _collect_inline_zones_with_emphasis(
        self, source: bytes, inline_ranges: list[Range]
    ) -> tuple[list[ExclusionZone], list[tuple[int, int]]]:
        """Parse inline grammar, collect exclusions and emphasis ranges."""
        inline_parser = Parser(self._inline_language, included_ranges=inline_ranges)
        inline_tree = inline_parser.parse(source)
        zones: list[ExclusionZone] = []
        emphasis_ranges: list[tuple[int, int]] = []
        _walk_inline_with_emphasis(inline_tree.root_node, zones, emphasis_ranges)
        return zones, emphasis_ranges

    def _collect_regex_zones(self, source: bytes) -> list[ExclusionZone]:
        """Collect Obsidian-specific zones via regex on decoded text."""
        text = source.decode("utf-8")
        zones: list[ExclusionZone] = []

        for pattern, kind in [
            (WIKILINK_RE, "wikilink"),
            (ARXIV_RE, "arxiv"),
            (BARE_URL_RE, "bare_url"),
        ]:
            for m in pattern.finditer(text):
                start_byte = len(text[: m.start()].encode("utf-8"))
                end_byte = len(text[: m.end()].encode("utf-8"))
                zones.append(ExclusionZone(start_byte, end_byte, kind))

        return zones


# -- tree walking ---------------------------------------------------------


def _walk_block(
    node: Node,
    zones: list[ExclusionZone],
    inline_ranges: list[Range],
) -> None:
    """Recursively walk block tree, collecting zones and inline ranges."""
    if node.type in BLOCK_EXCLUSION_TYPES:
        zones.append(ExclusionZone(node.start_byte, node.end_byte, node.type))
        return  # do not recurse into excluded blocks

    if node.type == "inline" or node.type == "pipe_table_cell":
        inline_ranges.append(
            Range(
                start_point=node.start_point,
                end_point=node.end_point,
                start_byte=node.start_byte,
                end_byte=node.end_byte,
            )
        )

    for child in node.children:
        _walk_block(child, zones, inline_ranges)


def _walk_inline(node: Node, zones: list[ExclusionZone]) -> None:
    """Recursively walk inline tree, collecting exclusion zones."""
    if node.type in INLINE_EXCLUSION_TYPES:
        zones.append(ExclusionZone(node.start_byte, node.end_byte, node.type))
        return

    if node.type == "inline_link":
        # Only exclude the link_destination (URL portion), not link_text
        for child in node.children:
            if child.type == "link_destination":
                zones.append(
                    ExclusionZone(child.start_byte, child.end_byte, "link_destination")
                )
        # Also exclude the parentheses surrounding the URL
        # The inline_link structure is: [text](url)
        # We need to exclude from '(' to ')' inclusive
        _exclude_link_parens(node, zones)
        return

    for child in node.children:
        _walk_inline(child, zones)


def _walk_inline_with_emphasis(
    node: Node,
    zones: list[ExclusionZone],
    emphasis_ranges: list[tuple[int, int]],
) -> None:
    """Walk inline tree, collecting exclusion zones and emphasis ranges."""
    if node.type in INLINE_EXCLUSION_TYPES:
        zones.append(ExclusionZone(node.start_byte, node.end_byte, node.type))
        return

    if node.type == "inline_link":
        for child in node.children:
            if child.type == "link_destination":
                zones.append(
                    ExclusionZone(child.start_byte, child.end_byte, "link_destination")
                )
        _exclude_link_parens(node, zones)
        return

    if node.type in ("emphasis", "strong_emphasis"):
        emphasis_ranges.append((node.start_byte, node.end_byte))
        # Continue recursing to find nested exclusions inside emphasis
        for child in node.children:
            _walk_inline_with_emphasis(child, zones, emphasis_ranges)
        return

    for child in node.children:
        _walk_inline_with_emphasis(child, zones, emphasis_ranges)


def _exclude_link_parens(node: Node, zones: list[ExclusionZone]) -> None:
    """Exclude the parenthesized URL portion of an inline_link: (url)."""
    # Find link_destination to determine '(' and ')' range
    for child in node.children:
        if child.type == "link_destination":
            # '(' is one byte before link_destination, ')' is one byte after
            paren_start = child.start_byte - 1
            paren_end = child.end_byte + 1
            if paren_start >= node.start_byte and paren_end <= node.end_byte:
                zones.append(
                    ExclusionZone(paren_start, paren_end, "link_parens")
                )
            break


# -- zone merging ----------------------------------------------------------


def merge_zones(zones: list[ExclusionZone]) -> list[tuple[int, int]]:
    """
    Sort and merge overlapping exclusion zones.

    Returns:
        Sorted list of non-overlapping (start, end) byte offset tuples.
    """
    if not zones:
        return []

    sorted_zones = sorted(zones, key=lambda z: (z.start, z.end))
    merged: list[tuple[int, int]] = []
    current_start, current_end = sorted_zones[0].start, sorted_zones[0].end

    for zone in sorted_zones[1:]:
        if zone.start <= current_end:
            current_end = max(current_end, zone.end)
        else:
            merged.append((current_start, current_end))
            current_start, current_end = zone.start, zone.end

    merged.append((current_start, current_end))
    return merged
