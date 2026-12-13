import pytest

from gbt7714_lint.cli import main
from gbt7714_lint.linter import fix_text

ROW = "[1] EINSTEIN A. Relativity [M]. New York: Crown, 1961"


@pytest.mark.parametrize(("options", "expected"), [
    (["--select", "w109"], ROW + "."),
    (["--select", "W101,W111", "--ignore", "W111"], ROW.replace("EINSTEIN", "Einstein")),
    (["--ignore", "W101,W111"], ROW + "."),
    (["--select", "W104"], ROW),
    (["--select", "W109", "--ignore", "W109"], ROW),
])
def test_rule_filters_also_control_actual_fixes(tmp_path, options, expected):
    src = tmp_path / "refs.txt"
    dst = tmp_path / "fixed.txt"
    src.write_text(ROW, encoding="utf-8")
    assert main([str(src), "--fix", *options, "-o", str(dst)]) == 0
    assert dst.read_text(encoding="utf-8") == expected
    assert src.read_text(encoding="utf-8") == ROW


def test_no_selected_fix_preserves_text_even_with_wrapping_and_blank_lines():
    text = "  [1]  EINSTEIN A. Example[M].\n   London, 1961.\n\n"
    assert fix_text(text, fix_rules=set())[0] == text
    assert fix_text(text, fix_rules={"W109"})[0] == text


def test_list_only_rule_is_not_a_reformat_request(tmp_path):
    src = tmp_path / "refs.txt"
    src.write_text("  [1]  Title[J]\n    continuation\n", encoding="utf-8")
    dst = tmp_path / "out.txt"
    main([str(src), "--select", "W108", "--fix", "-o", str(dst)])
    assert dst.read_bytes() == src.read_bytes()


@pytest.mark.parametrize("prefix", ["\t[1]   ", "   ", "1、", " [1]\t"])
def test_fixing_one_rule_preserves_label_padding_and_crlf(prefix):
    entry = ROW[4:]
    text = prefix + entry + "\r\n\r\n"
    assert fix_text(text, fix_rules={"W109"})[0] == text.replace(entry, entry + ".")


@pytest.mark.parametrize("option,empty", [("--select", ""), ("--select", " , "), ("--ignore", " ")])
def test_empty_filter_cannot_trigger_all_fixes(tmp_path, option, empty):
    src = tmp_path / "refs.txt"
    src.write_text(ROW, encoding="utf-8")
    with pytest.raises(SystemExit) as error:
        main([str(src), option, empty, "--fix", "-o", str(src)])
    assert error.value.code == 2
    assert src.read_text(encoding="utf-8") == ROW


def test_empty_input_heading_is_not_an_assurance_of_compliance(tmp_path, capsys):
    src = tmp_path / "refs.txt"
    src.write_text("参考文献\n", encoding="utf-8")
    main([str(src)])
    assert "没有识别到" in capsys.readouterr().out
