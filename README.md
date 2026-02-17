# obsidian-format-japanese-note

A CLI tool that applies deterministic formatting rules to Japanese Obsidian markdown notes. Replaces the LLM-based `/format-japanese-note` custom command with a fast, rule-based alternative.

## Features

- Converts half-width parentheses to full-width
- Inserts spaces at ASCII/Japanese character boundaries
- Converts half-width colons to full-width
- Preserves code blocks, inline code, URLs, LaTeX math, and Obsidian syntax
- Creates timestamped backups before modifying files

## Requirements

- Python 3.11+
- Git (for colored diff display)
- tree-sitter, tree-sitter-markdown

## Setup

```bash
conda create -n obsidian-format-japanese-note python=3.11 -y
conda activate obsidian-format-japanese-note
pip install -r requirements.txt
```

## Usage

```bash
python main.py <path> [--yes]
```

By default, shows a colored diff (via `git diff --no-index`) and asks for confirmation before applying changes.

### Arguments

| Argument | Required | Description |
|----------|----------|-------------|
| `path` | Yes | `.md` file or directory (recursive) |
| `--yes`, `-y` | No | Apply changes without confirmation |

### Examples

```bash
# Format a single file (shows diff, asks for confirmation)
python main.py "inbox/note.md"

# Format all files in a directory (confirms per file)
python main.py "inbox/"

# Apply without confirmation
python main.py "inbox/note.md" --yes
python main.py "inbox/" -y
```

## Formatting Rules

Rules are applied in order: Rule 3 → Rule 2 → Rule 1.

### Rule 3: Parentheses

Half-width `()` → full-width `（）`.

| Before | After |
|--------|-------|
| `テスト(test)` | `テスト（test）` |
| `(2026年1月)` | `（2026年1月）` |

### Rule 2: Spacing

Insert space at ASCII ↔ Japanese character boundaries. Also insert space around emphasis markers `**`/`*`.

| Before | After |
|--------|-------|
| `VGGTは` | `VGGT は` |
| `モデルVGGT` | `モデル VGGT` |
| `3D生成` | `3D 生成` |
| `これは**強調**です` | `これは **強調** です` |

### Rule 1: Colon

Half-width `:` → full-width `：`. Inserts a space after `：` when followed by URL or Markdown/Obsidian syntax.

| Before | After |
|--------|-------|
| `**GitHub**:` | `**GitHub** ：` |
| `参照:[[note]]` | `参照： [[note]]` |
| `参考:https://...` | `参考： https://...` |

### Exclusion Zones

The following are excluded from all formatting rules:

- YAML frontmatter (`--- ... ---`)
- Fenced code blocks (`` ``` ... ``` ``)
- Inline code (`` ` ... ` ``)
- URLs (`https://...`)
- Markdown links URL portion (`[text](url)`)
- Obsidian internal links (`[[...]]`)
- Obsidian embeds (`![[...]]`)
- LaTeX math (`$...$`, `$$...$$`)
- arXiv IDs (`arXiv:2601.04090`)

## Backups

Before modifying any file, a backup is saved to `backups/` with a timestamp:

```
backups/note_20260217_143022_456.md
```

Clean up old backups manually as needed.

## License

[MIT](LICENSE)
