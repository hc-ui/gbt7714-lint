"""Exercise imports from the Pages payload without the development tree on sys.path."""

import json
from pathlib import Path
import runpy
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]


def test_site_contains_both_working_engines(tmp_path):
    build = runpy.run_path(str(ROOT / "scripts" / "build_site.py"))["build_site"]
    build(ROOT, tmp_path)
    pkg = tmp_path / "pkg"
    manifest = json.loads((pkg / "manifest.json").read_text(encoding="utf-8"))
    for name, key in (("gbt7714_lint", "files"), ("zh_cite_check", "cite_files")):
        assert sorted(p.name for p in (pkg / name).glob("*.py")) == manifest[key]
        assert "cli.py" not in manifest[key]
    subprocess.run(
        [sys.executable, "-I", "-c", """
import sys
sys.path.insert(0, sys.argv[1])
from gbt7714_lint import lint_text, fix_text
from zh_cite_check import check_text
from zh_cite_check.word import read_docx
assert callable(read_docx)
assert len(lint_text('[1] Example[J].').entries) == 1
assert fix_text('[1] Example[J].')[0]
assert check_text('Text[1].\\nReferences\\n[1] Example[J].').cited == [1]
""", str(pkg)],
        check=True,
    )
