"""Protect the architecture document's file map.

Why this test matters: docs/architecture.md is a graded deliverable that tells
the jury and the next developer where each component lives. If a file is moved
or renamed and the document keeps the old path, the map becomes a lie. These
tests run scripts/check_docs_paths.py so drift fails the normal test suite.
"""
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SCRIPT = REPO / "scripts" / "check_docs_paths.py"


def test_architecture_doc_paths_exist():
    """Every backticked repo path in docs/architecture.md resolves to a real file or folder."""
    res = subprocess.run([sys.executable, str(SCRIPT), "docs/architecture.md"],
                         capture_output=True, text=True, cwd=REPO)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "OK:" in res.stdout


def test_check_docs_paths_fails_on_missing_path(tmp_path):
    """A bogus path must fail the check; runtime-only ignored data must not fail it."""
    doc = tmp_path / "bad.md"
    doc.write_text("See `backend/app/does_not_exist.py` and `data/processed/not_there.json`.",
                   encoding="utf-8")
    res = subprocess.run([sys.executable, str(SCRIPT), str(doc)],
                         capture_output=True, text=True, cwd=REPO)
    assert res.returncode == 1
    assert "MISSING: bad.md:1: backend/app/does_not_exist.py" in res.stdout
    assert "RUNTIME (git-ignored, skipped): bad.md:1: data/processed/not_there.json" in res.stdout
