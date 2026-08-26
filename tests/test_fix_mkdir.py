from gbt7714_lint.cli import main

SAMPLE = "[1] 张三. 题名[J]. 刊名, 2020, 1(1): 1-2."


def test_cli_fix_creates_missing_parent_dir(tmp_path):
    src = tmp_path / "refs.txt"
    src.write_text(SAMPLE, encoding="utf-8")
    dst = tmp_path / "nested" / "out.txt"
    assert main([str(src), "--fix", "-o", str(dst)]) in (0, 1)
    assert dst.is_file()
