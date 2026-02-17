"""Main formatter class for Japanese Obsidian notes."""

from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path

from .exclusion import ExclusionZoneCollector
from .rules import (
    apply_rule1_colon,
    apply_rule2_spacing,
    apply_rule3_parentheses,
    byte_offsets_to_char_offsets,
)


class JapaneseNoteFormatter:
    """Format Japanese Obsidian markdown notes with deterministic rules."""

    def __init__(self, project_root: Path | None = None) -> None:
        """
        Initialize the formatter.

        Args:
            project_root: Root of this project (for backups/ directory).
                          If None, backups are skipped.
        """
        self._collector = ExclusionZoneCollector()
        self._project_root = project_root

    def format_text(self, text: str) -> str:
        """
        Apply all formatting rules to markdown text.

        Rules applied in order: Rule 3 -> Rule 2 -> Rule 1.
        Exclusion zones are recollected before each rule.

        Args:
            text: Markdown content as string.

        Returns:
            Formatted markdown content.
        """
        # Rule 3: Parentheses
        source = text.encode("utf-8")
        byte_zones = self._collector.collect(source)
        char_zones = byte_offsets_to_char_offsets(source, byte_zones)
        text = apply_rule3_parentheses(text, char_zones)

        # Rule 2: Spacing (with emphasis ranges)
        source = text.encode("utf-8")
        byte_zones, byte_emph = self._collector.collect_with_emphasis(source)
        char_zones = byte_offsets_to_char_offsets(source, byte_zones)
        char_emph = byte_offsets_to_char_offsets(source, byte_emph)
        text = apply_rule2_spacing(text, char_zones, char_emph)

        # Rule 1: Colon
        source = text.encode("utf-8")
        byte_zones = self._collector.collect(source)
        char_zones = byte_offsets_to_char_offsets(source, byte_zones)
        text = apply_rule1_colon(text, char_zones)

        return text

    def format_file(self, path: Path) -> bool:
        """
        Format a single markdown file in-place.

        Creates a backup before modifying.

        Args:
            path: Path to the markdown file.

        Returns:
            True if the file was modified, False if unchanged.
        """
        original = path.read_text(encoding="utf-8")
        formatted = self.format_text(original)

        if formatted == original:
            return False

        self.write_formatted(path, formatted)
        return True

    def write_formatted(self, path: Path, formatted: str) -> None:
        """
        Write pre-formatted text to a file with backup.

        Args:
            path: Path to the markdown file.
            formatted: Already-formatted text to write.
        """
        self._backup(path)
        path.write_text(formatted, encoding="utf-8")

    def format_directory(self, path: Path) -> dict[str, int]:
        """
        Format all markdown files in a directory recursively.

        Args:
            path: Path to the directory.

        Returns:
            Dict with keys 'total', 'modified', 'unchanged', 'errors'.
        """
        stats = {"total": 0, "modified": 0, "unchanged": 0, "errors": 0}

        for md_file in sorted(path.rglob("*.md")):
            if self._should_skip(md_file):
                continue
            stats["total"] += 1
            try:
                modified = self.format_file(md_file)
                if modified:
                    stats["modified"] += 1
                    print(f"  {md_file}: modified")
                else:
                    stats["unchanged"] += 1
            except Exception as e:
                stats["errors"] += 1
                print(f"  {md_file}: error ({e})")

        return stats

    # -- internal helpers --------------------------------------------------

    def _backup(self, path: Path) -> None:
        """Copy the original file to the backups directory."""
        if self._project_root is None:
            return

        backup_dir = self._project_root / "backups"
        backup_dir.mkdir(exist_ok=True)

        now = datetime.now()
        timestamp = now.strftime("%Y%m%d_%H%M%S") + f"_{now.microsecond // 1000:03d}"
        backup_name = f"{path.stem}_{timestamp}{path.suffix}"
        shutil.copy2(path, backup_dir / backup_name)

    @staticmethod
    def _should_skip(path: Path) -> bool:
        """Check if a file should be skipped during directory processing."""
        skip_dirs = {".obsidian", ".trash", "attachments", ".git"}
        return any(part in skip_dirs for part in path.parts)
