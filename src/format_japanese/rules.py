"""Formatting rules for Japanese Obsidian notes."""

from __future__ import annotations

import re

# Character class patterns
JAPANESE_RE = re.compile(r"[\u3040-\u309F\u30A0-\u30FF\u4E00-\u9FFF]")
ASCII_ALNUM_RE = re.compile(r"[A-Za-z0-9]")

# Full-width parentheses
FW_OPEN_PAREN = "\uff08"  # （
FW_CLOSE_PAREN = "\uff09"  # ）

# Full-width colon
FW_COLON = "\uff1a"  # ：

# URL scheme prefixes that should not have their colon converted
_URL_SCHEME_RE = re.compile(r"(https?|ftp|mailto)$")

# Patterns requiring space after full-width colon
_AFTER_COLON_SPACE_RE = re.compile(
    r"^(https?://|ftp://|\[\[|!\[\[|\[|`)"
)


def byte_offsets_to_char_offsets(
    source_bytes: bytes,
    byte_ranges: list[tuple[int, int]],
) -> list[tuple[int, int]]:
    """
    Convert byte-offset ranges to character-offset ranges.

    Args:
        source_bytes: Original UTF-8 encoded content.
        byte_ranges: List of (start_byte, end_byte) tuples.

    Returns:
        List of (start_char, end_char) tuples in the decoded string.
    """
    if not byte_ranges:
        return []

    text = source_bytes.decode("utf-8")

    byte_to_char: dict[int, int] = {}
    byte_pos = 0
    for char_idx, ch in enumerate(text):
        byte_to_char[byte_pos] = char_idx
        byte_pos += len(ch.encode("utf-8"))
    byte_to_char[byte_pos] = len(text)

    result: list[tuple[int, int]] = []
    for start_byte, end_byte in byte_ranges:
        start_char = byte_to_char.get(start_byte, 0)
        end_char = byte_to_char.get(end_byte, len(text))
        result.append((start_char, end_char))
    return result


# ---------------------------------------------------------------------------
# Segment-based processing
# ---------------------------------------------------------------------------


def _split_segments(
    text: str, exclusion_ranges: list[tuple[int, int]]
) -> list[tuple[str, bool]]:
    """
    Split text into (segment, is_excluded) pairs.

    Args:
        text: Full text content.
        exclusion_ranges: Sorted, non-overlapping char-offset ranges.

    Returns:
        List of (substring, is_excluded) tuples covering the entire text.
    """
    segments: list[tuple[str, bool]] = []
    pos = 0
    for start, end in exclusion_ranges:
        if pos < start:
            segments.append((text[pos:start], False))
        segments.append((text[start:end], True))
        pos = end
    if pos < len(text):
        segments.append((text[pos:], False))
    return segments


def _apply_to_segments(
    text: str,
    exclusion_ranges: list[tuple[int, int]],
    transform_fn: callable,
) -> str:
    """
    Apply a transformation only to non-excluded segments.

    Args:
        text: Full text content.
        exclusion_ranges: Sorted, non-overlapping char-offset ranges.
        transform_fn: Function(str) -> str applied to each non-excluded segment.

    Returns:
        Reassembled text.
    """
    segments = _split_segments(text, exclusion_ranges)
    parts: list[str] = []
    for segment, is_excluded in segments:
        if is_excluded:
            parts.append(segment)
        else:
            parts.append(transform_fn(segment))
    return "".join(parts)


# ---------------------------------------------------------------------------
# Rule 3: Half-width parentheses -> Full-width parentheses
# ---------------------------------------------------------------------------


def _transform_parentheses(segment: str) -> str:
    """Convert half-width parentheses to full-width in a text segment."""
    return segment.replace("(", FW_OPEN_PAREN).replace(")", FW_CLOSE_PAREN)


def apply_rule3_parentheses(
    text: str,
    exclusion_ranges: list[tuple[int, int]],
) -> str:
    """
    Rule 3: Convert half-width parentheses to full-width.

    Applied outside exclusion zones. Markdown link (url) portions are
    already in the exclusion zones from tree-sitter parsing.
    """
    return _apply_to_segments(text, exclusion_ranges, _transform_parentheses)


# ---------------------------------------------------------------------------
# Rule 2: Space insertion at ASCII/Japanese boundaries
# ---------------------------------------------------------------------------


def _is_japanese(ch: str) -> bool:
    return bool(JAPANESE_RE.match(ch))


def _is_ascii_alnum(ch: str) -> bool:
    return bool(ASCII_ALNUM_RE.match(ch))


def _is_paren(ch: str) -> bool:
    return ch in ("(", ")", FW_OPEN_PAREN, FW_CLOSE_PAREN)


def apply_rule2_spacing(
    text: str,
    exclusion_ranges: list[tuple[int, int]],
    emphasis_ranges: list[tuple[int, int]] | None = None,
) -> str:
    """
    Rule 2: Insert space at ASCII/Japanese boundaries.

    Also inserts spaces around emphasis markers ** and * when adjacent
    to non-space characters (except at line start/end).

    All insertion positions are computed on the original text, then
    applied atomically from right to left to avoid offset shift issues.

    Args:
        text: Full text content.
        exclusion_ranges: Char-offset exclusion ranges.
        emphasis_ranges: Char-offset ranges of emphasis/strong_emphasis nodes.
    """
    insertions: set[int] = set()

    # Boundary spacing: find insertion points in non-excluded segments
    _collect_boundary_insertions(text, exclusion_ranges, insertions)

    # Emphasis marker spacing
    if emphasis_ranges:
        _collect_emphasis_insertions(text, exclusion_ranges, emphasis_ranges, insertions)

    if not insertions:
        return text

    # Apply all insertions right to left
    chars = list(text)
    for pos in sorted(insertions, reverse=True):
        # Skip if space already exists at this boundary
        if pos > 0 and text[pos - 1] == " ":
            continue
        if pos < len(text) and text[pos] == " ":
            continue
        chars.insert(pos, " ")

    return "".join(chars)


def _collect_boundary_insertions(
    text: str,
    exclusion_ranges: list[tuple[int, int]],
    insertions: set[int],
) -> None:
    """Find positions needing boundary spaces in non-excluded text."""
    # Build set of excluded positions for fast lookup
    excluded = set()
    for start, end in exclusion_ranges:
        for i in range(start, end):
            excluded.add(i)

    for i in range(len(text) - 1):
        if i in excluded or (i + 1) in excluded:
            continue

        curr = text[i]
        nxt = text[i + 1]

        # Skip if either side is a parenthesis
        if _is_paren(curr) or _is_paren(nxt):
            continue

        # Skip tag boundaries: # followed by alnum
        if curr == "#" and _is_ascii_alnum(nxt):
            continue

        need_space = False
        if _is_ascii_alnum(curr) and _is_japanese(nxt):
            need_space = True
        elif _is_japanese(curr) and _is_ascii_alnum(nxt):
            need_space = True

        if need_space:
            insertions.add(i + 1)


def _collect_emphasis_insertions(
    text: str,
    exclusion_ranges: list[tuple[int, int]],
    emphasis_ranges: list[tuple[int, int]],
    insertions: set[int],
) -> None:
    """Find positions needing spaces around emphasis markers."""
    for emph_start, emph_end in emphasis_ranges:
        if _in_exclusion(emph_start, exclusion_ranges):
            continue
        if emph_start >= len(text) or emph_end > len(text):
            continue

        line_start = text.rfind("\n", 0, emph_start) + 1
        line_end = text.find("\n", emph_end)
        if line_end == -1:
            line_end = len(text)

        # Space before opening marker (unless at line start)
        if emph_start > line_start:
            prev_char = text[emph_start - 1]
            if prev_char not in " \t":
                insertions.add(emph_start)

        # Space after closing marker (unless at line end)
        if emph_end < line_end:
            next_char = text[emph_end]
            if next_char not in " \t\n":
                insertions.add(emph_end)


def _in_exclusion(pos: int, exclusion_ranges: list[tuple[int, int]]) -> bool:
    """Check if a position falls within any exclusion range."""
    for start, end in exclusion_ranges:
        if start <= pos < end:
            return True
    return False


# ---------------------------------------------------------------------------
# Rule 1: Half-width colon -> Full-width colon
# ---------------------------------------------------------------------------


def _transform_colon(segment: str) -> str:
    """Convert half-width colons to full-width, with context checks."""
    if ":" not in segment:
        return segment

    result: list[str] = []
    i = 0
    while i < len(segment):
        if segment[i] != ":":
            result.append(segment[i])
            i += 1
            continue

        # Check if this colon is part of a URL scheme
        prefix = "".join(result)
        if _URL_SCHEME_RE.search(prefix):
            result.append(":")
            i += 1
            continue

        # Convert to full-width
        result.append(FW_COLON)

        # Check if we need to insert a space after the colon
        rest = segment[i + 1 :]
        if rest and _AFTER_COLON_SPACE_RE.match(rest) and not rest.startswith(" "):
            result.append(" ")

        i += 1

    return "".join(result)


def apply_rule1_colon(
    text: str,
    exclusion_ranges: list[tuple[int, int]],
) -> str:
    """
    Rule 1: Convert half-width colon to full-width.

    Skips URL schemes (http:, https:, ftp:, mailto:).
    After conversion, inserts space if followed by URL/Markdown/Obsidian syntax.
    arXiv colons are already in exclusion zones.
    """
    return _apply_to_segments(text, exclusion_ranges, _transform_colon)
