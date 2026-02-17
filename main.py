#!/usr/bin/env python3
"""CLI entry point for Japanese Obsidian note formatter."""

import argparse
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent / 'src'))

from format_japanese import JapaneseNoteFormatter


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        prog='format-japanese-note',
        description=textwrap.dedent('''\
            Apply deterministic formatting rules to Japanese Obsidian notes.

            Rules applied (in order):
              Rule 3: Half-width () to full-width parentheses
              Rule 2: Space insertion at ASCII/Japanese boundaries
              Rule 1: Half-width : to full-width colon

            By default, shows a git diff and asks for confirmation before
            applying changes. Use --yes to skip confirmation.
        '''),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    parser.add_argument(
        'path',
        type=Path,
        help='Path to a .md file or directory to format',
    )

    parser.add_argument(
        '--yes', '-y',
        action='store_true',
        help='Apply changes without confirmation',
    )

    return parser.parse_args()


def validate_args(args: argparse.Namespace) -> None:
    """
    Validate parsed arguments.

    Raises:
        ValueError: If arguments are invalid
    """
    if not args.path.exists():
        raise ValueError(f"Path does not exist: {args.path}")

    if args.path.is_file() and args.path.suffix != '.md':
        raise ValueError(f"File is not a Markdown file: {args.path}")


def show_git_diff(path: Path, formatted: str) -> bool:
    """
    Show colored diff via git diff --no-index.

    Args:
        path: Path to the original file.
        formatted: Formatted text to compare against.

    Returns:
        True if there are differences, False otherwise.
    """
    with tempfile.NamedTemporaryFile(
        mode='w', suffix='.md', encoding='utf-8', delete=False,
    ) as tmp:
        tmp.write(formatted)
        tmp_path = Path(tmp.name)

    try:
        # Let git write directly to stdout to avoid encoding issues
        # on Windows (cp932 vs UTF-8). Return code 1 means differences found.
        result = subprocess.run(
            [
                'git', 'diff', '--no-index', '--color=always',
                '--', str(path), str(tmp_path),
            ],
        )
        return result.returncode == 1
    finally:
        tmp_path.unlink(missing_ok=True)


def ask_confirm() -> bool:
    """Ask user for confirmation. Returns True if user agrees."""
    try:
        answer = input("Apply changes? [y/N] ").strip().lower()
        return answer in ('y', 'yes')
    except EOFError:
        return False


def process_file(
    formatter: JapaneseNoteFormatter,
    path: Path,
    auto_yes: bool,
) -> str:
    """
    Process a single file: format, show diff, confirm, apply.

    Returns:
        'modified', 'unchanged', 'skipped', or 'error'.
    """
    original = path.read_text(encoding='utf-8')
    formatted = formatter.format_text(original)

    if formatted == original:
        return 'unchanged'

    if auto_yes:
        formatter.write_formatted(path, formatted)
        return 'modified'

    has_diff = show_git_diff(path, formatted)
    if not has_diff:
        return 'unchanged'

    if ask_confirm():
        formatter.write_formatted(path, formatted)
        return 'modified'
    else:
        return 'skipped'


def main() -> int:
    """
    Main entry point.

    Returns:
        Exit code: 0=success, 1=error, 130=interrupted
    """
    try:
        args = parse_args()
        validate_args(args)

        formatter = JapaneseNoteFormatter(
            project_root=Path(__file__).parent,
        )

        if args.path.is_file():
            status = process_file(formatter, args.path, args.yes)
            print(f"{args.path}: {status}")
            return 0
        else:
            stats = {'total': 0, 'modified': 0, 'unchanged': 0, 'skipped': 0, 'errors': 0}

            for md_file in sorted(args.path.rglob('*.md')):
                if formatter._should_skip(md_file):
                    continue
                stats['total'] += 1
                try:
                    status = process_file(formatter, md_file, args.yes)
                    stats[status] += 1
                    if status != 'unchanged':
                        print(f"  {md_file}: {status}")
                except Exception as e:
                    stats['errors'] += 1
                    print(f"  {md_file}: error ({e})")

            parts = [
                f"{stats['total']} files",
                f"{stats['modified']} modified",
                f"{stats['unchanged']} unchanged",
            ]
            if stats['skipped'] > 0:
                parts.append(f"{stats['skipped']} skipped")
            if stats['errors'] > 0:
                parts.append(f"{stats['errors']} errors")
            print(f"Done: {', '.join(parts)}")
            return 0

    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    except FileNotFoundError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nCancelled.", file=sys.stderr)
        return 130
    except Exception as e:
        print(f"Unexpected error: {e}", file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
