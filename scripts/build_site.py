"""Assemble the GitHub Pages demo using the same two engines as the CLI."""

import json
import shutil
from pathlib import Path


def build_site(root: Path, site: Path) -> None:
    shutil.copytree(root / "docs", site, dirs_exist_ok=True)
    manifest = {}
    for package, key in (("gbt7714_lint", "files"), ("zh_cite_check", "cite_files")):
        target = site / "pkg" / package
        target.mkdir(parents=True, exist_ok=True)
        files = sorted(p for p in (root / "src" / package).glob("*.py")
                       if p.name not in {"__main__.py", "cli.py"})
        for src in files:
            shutil.copyfile(src, target / src.name)
        manifest[key] = [src.name for src in files]
    (site / "pkg" / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")


if __name__ == "__main__":
    project = Path(__file__).resolve().parents[1]
    build_site(project, project / "_site")
