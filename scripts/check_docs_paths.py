"""Fail when a backticked repository path in a document does not exist.

Why this script exists: docs/architecture.md is a graded deliverable and a map
of the tree. A path that was renamed in code but not in the document misleads the
jury and the next developer. This checker turns that drift into a test failure
instead of a review comment.

What it does:
- reads the Markdown files given on the command line (default: docs/architecture.md);
- takes every inline code span (`...`);
- keeps the spans that look like repository paths (a known top-level folder or a
  known file extension), and skips URLs, commands, units, globs and placeholders;
- fails (exit code 1) when a kept path is missing from the working tree.

Runtime-only folders that are git-ignored (data/processed, data/raw,
evaluation/results) are reported as "runtime" and do not fail a clean clone,
because a fresh clone has not run the refresh jobs yet.

Usage (from the repo root):
    python scripts/check_docs_paths.py
    python scripts/check_docs_paths.py docs/architecture.md docs/data_sources.md
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Top-level folders that hold repository paths. A code span starting with one of
# these is treated as a path, not as prose or a command.
PATH_PREFIXES = ("backend/", "frontend/", "data/", "docs/", "scripts/",
                 "contracts/", "evaluation/")

# Root-level files that may be mentioned without a folder prefix.
ROOT_FILES = ("README.md", "docker-compose.yml", ".env.example", ".gitignore", "Makefile")

# Git-ignored outputs: absent in a clean clone until the refresh jobs run.
RUNTIME_PREFIXES = ("data/processed/", "data/raw/", "evaluation/results/")

# File suffixes that make a bare token a path even without a known prefix.
PATH_SUFFIXES = (".py", ".md", ".json", ".yaml", ".yml", ".geojson", ".tsx",
                 ".ts", ".nc", ".toml", ".txt", ".css")

CODE_SPAN = re.compile(r"`([^`\n]+)`")
TRAILING_PUNCT = ".,;:"


def _is_path(token: str) -> bool:
    """True when a code span should be checked as a repository path."""
    if not token or any(ch in token for ch in " <>{}*\\"):
        return False
    if token.startswith(("http://", "https://", "www.", "/")):
        return False
    # Units (m/s, km/h, mg/m3) contain a slash but never start with a repo folder.
    if token.startswith(PATH_PREFIXES):
        return True
    if token in ROOT_FILES:
        return True
    return token.endswith(PATH_SUFFIXES)


def _clean(token: str) -> str:
    token = token.strip()
    if "#" in token:                      # drop a heading anchor if one was written
        token = token.split("#", 1)[0]
    return token.rstrip(TRAILING_PUNCT)


def check_file(path: Path) -> tuple[list[tuple[int, str]], list[tuple[int, str]]]:
    """Return (missing, runtime) paths with 1-based line numbers."""
    text = path.read_text(encoding="utf-8")
    missing: list[tuple[int, str]] = []
    runtime: list[tuple[int, str]] = []
    for match in CODE_SPAN.finditer(text):
        token = _clean(match.group(1))
        if not _is_path(token):
            continue
        line = text.count("\n", 0, match.start()) + 1
        target = ROOT / token
        if target.exists():
            continue
        if token.startswith(RUNTIME_PREFIXES):
            runtime.append((line, token))
        else:
            missing.append((line, token))
    return missing, runtime


def main() -> int:
    parser = argparse.ArgumentParser(description="Check backticked repo paths in docs.")
    parser.add_argument("docs", nargs="*", default=["docs/architecture.md"],
                        help="Markdown files to check (default: docs/architecture.md)")
    args = parser.parse_args()

    total_missing = 0
    total_runtime = 0
    for name in args.docs:
        doc = Path(name)
        if not doc.is_absolute():
            doc = ROOT / doc
        if not doc.exists():
            print(f"MISSING DOC: {name}")
            total_missing += 1
            continue
        missing, runtime = check_file(doc)
        total_missing += len(missing)
        total_runtime += len(runtime)
        for line, token in runtime:
            print(f"RUNTIME (git-ignored, skipped): {doc.name}:{line}: {token}")
        for line, token in missing:
            print(f"MISSING: {doc.name}:{line}: {token}")
        print(f"CHECKED: {doc.name} - {len(missing)} missing, {len(runtime)} runtime-only")

    if total_missing:
        print(f"FAIL: {total_missing} backticked path(s) do not exist.")
        return 1
    print(f"OK: all backticked paths exist ({total_runtime} runtime-only path(s) skipped).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
