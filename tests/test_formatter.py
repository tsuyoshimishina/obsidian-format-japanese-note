"""Integration tests for JapaneseNoteFormatter."""

import pytest
from pathlib import Path

from format_japanese.formatter import JapaneseNoteFormatter


@pytest.fixture
def formatter(tmp_path):
    return JapaneseNoteFormatter(project_root=tmp_path)


@pytest.fixture
def formatter_no_backup():
    return JapaneseNoteFormatter(project_root=None)


class TestFormatText:
    def test_all_rules_applied(self, formatter_no_backup):
        text = "\u30c6\u30b9\u30c8(test):\u8aac\u660e"
        result = formatter_no_backup.format_text(text)
        # Rule 3: () -> full-width
        assert "\uff08" in result
        assert "\uff09" in result
        # Rule 2: no space around test inside parens (paren exclusion)
        assert "\uff08test\uff09" in result
        # Rule 1: colon
        assert "\uff1a" in result

    def test_rule_order_matters(self, formatter_no_backup):
        # Rule 3 first (parentheses), then Rule 2 (spacing), then Rule 1 (colon)
        text = "VGGT\u306f(model):\u8aac\u660e"
        result = formatter_no_backup.format_text(text)
        # Should have full-width parens, spaces, and full-width colon
        assert "\uff08" in result
        assert "VGGT \u306f" in result
        assert "\uff1a" in result

    def test_exclusion_zones_respected(self, formatter_no_backup):
        text = "---\ntitle: test\n---\n`code()` and https://example.com"
        result = formatter_no_backup.format_text(text)
        # Frontmatter colon preserved
        assert "title: test" in result
        # Code span preserved
        assert "`code()`" in result
        # URL preserved
        assert "https://example.com" in result

    def test_empty_text(self, formatter_no_backup):
        assert formatter_no_backup.format_text("") == ""

    def test_no_changes_needed(self, formatter_no_backup):
        text = "plain text without any formatting needed"
        assert formatter_no_backup.format_text(text) == text

    def test_idempotent(self, formatter_no_backup):
        text = "VGGT\u306f(model):\u8aac\u660e test\u30c6\u30b9\u30c8"
        first = formatter_no_backup.format_text(text)
        second = formatter_no_backup.format_text(first)
        assert first == second

    def test_real_world_sample(self, formatter_no_backup):
        text = (
            "---\n"
            "tags: [paper]\n"
            "---\n"
            "\n"
            "# VGGT\u306e\u6982\u8981\n"
            "\n"
            "**GitHub**: https://github.com/example\n"
            "\n"
            "VGGT\u306f3D\u751f\u6210\u306e\u30e2\u30c7\u30eb(geometric latents)\u3092\u4f7f\u7528\u3002\n"
            "\n"
            "\u53c2\u7167: [[related note]]\n"
            "\n"
            "```python\n"
            "model = VGGT()\n"
            "```\n"
        )
        result = formatter_no_backup.format_text(text)
        # Frontmatter preserved
        assert "tags: [paper]" in result
        # Code block preserved
        assert "model = VGGT()" in result
        # Wikilink preserved
        assert "[[related note]]" in result
        # Parentheses converted
        assert "\uff08geometric latents\uff09" in result
        # Spacing inserted
        assert "VGGT \u306f" in result
        assert "3D \u751f\u6210" in result
        # Colon converted; emphasis spacing adds space before colon
        assert "**GitHub** \uff1a" in result


class TestFormatFile:
    def test_file_modified(self, formatter, tmp_path):
        f = tmp_path / "test.md"
        f.write_text("test\u30c6\u30b9\u30c8", encoding="utf-8")
        result = formatter.format_file(f)
        assert result is True
        assert f.read_text(encoding="utf-8") == "test \u30c6\u30b9\u30c8"

    def test_file_unchanged(self, formatter, tmp_path):
        f = tmp_path / "test.md"
        f.write_text("no changes needed", encoding="utf-8")
        result = formatter.format_file(f)
        assert result is False

    def test_backup_created(self, formatter, tmp_path):
        f = tmp_path / "test.md"
        f.write_text("test\u30c6\u30b9\u30c8", encoding="utf-8")
        formatter.format_file(f)
        backup_dir = tmp_path / "backups"
        assert backup_dir.exists()
        backups = list(backup_dir.glob("test_*.md"))
        assert len(backups) == 1
        assert backups[0].read_text(encoding="utf-8") == "test\u30c6\u30b9\u30c8"

    def test_no_backup_when_unchanged(self, formatter, tmp_path):
        f = tmp_path / "test.md"
        f.write_text("no changes needed", encoding="utf-8")
        formatter.format_file(f)
        backup_dir = tmp_path / "backups"
        assert not backup_dir.exists()


class TestFormatDirectory:
    def test_directory_stats(self, formatter, tmp_path):
        (tmp_path / "a.md").write_text("test\u30c6\u30b9\u30c8", encoding="utf-8")
        (tmp_path / "b.md").write_text("no changes", encoding="utf-8")
        stats = formatter.format_directory(tmp_path)
        assert stats["total"] == 2
        assert stats["modified"] == 1
        assert stats["unchanged"] == 1
        assert stats["errors"] == 0

    def test_skips_obsidian_dirs(self, formatter, tmp_path):
        dot_obsidian = tmp_path / ".obsidian"
        dot_obsidian.mkdir()
        (dot_obsidian / "test.md").write_text("test\u30c6\u30b9\u30c8", encoding="utf-8")
        (tmp_path / "real.md").write_text("test\u30c6\u30b9\u30c8", encoding="utf-8")
        stats = formatter.format_directory(tmp_path)
        assert stats["total"] == 1


class TestWriteFormatted:
    def test_writes_content(self, formatter, tmp_path):
        f = tmp_path / "test.md"
        f.write_text("original", encoding="utf-8")
        formatter.write_formatted(f, "formatted")
        assert f.read_text(encoding="utf-8") == "formatted"

    def test_creates_backup(self, formatter, tmp_path):
        f = tmp_path / "test.md"
        f.write_text("original", encoding="utf-8")
        formatter.write_formatted(f, "formatted")
        backup_dir = tmp_path / "backups"
        assert backup_dir.exists()
        backups = list(backup_dir.glob("test_*.md"))
        assert len(backups) == 1
        assert backups[0].read_text(encoding="utf-8") == "original"

    def test_no_backup_without_project_root(self, formatter_no_backup, tmp_path):
        f = tmp_path / "test.md"
        f.write_text("original", encoding="utf-8")
        formatter_no_backup.write_formatted(f, "formatted")
        assert f.read_text(encoding="utf-8") == "formatted"
