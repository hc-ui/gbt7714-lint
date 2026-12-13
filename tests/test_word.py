import json
import zipfile

import pytest

from gbt7714_lint.cli import main as lint
from zh_cite_check.cli import main as cite


def document(tmp_path, body):
    path = tmp_path / "论文.docx"
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("word/document.xml", (
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            f'<w:body>{body}</w:body></w:document>'
        ))
    return path


def para(text):
    return f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>"


BODY = (
    "<w:p><w:r><w:t>正文[</w:t></w:r><w:r><w:t>1]</w:t></w:r>"
    "<w:del><w:r><w:delText>[9]</w:delText></w:r></w:del>"
    "<w:moveFrom><w:r><w:t>[8]</w:t></w:r></w:moveFrom>"
    "<w:r><w:instrText>field [7]</w:instrText></w:r></w:p>"
    "<w:tbl><w:tr><w:tc><w:p><w:ins><w:r><w:t>表格[2]</w:t></w:r></w:ins></w:p>"
    "</w:tc></w:tr></w:tbl>"
    + para("参考文献") + para("[1] 张三. 示例[J]. 学报, 2024.")
    + para("[2] 李四. 论文[M]. 北京: 出版社, 2025")
    + para("致谢") + para("[3] 后文编号。")
)


def test_numeric_references_in_word_body_and_table(tmp_path, capsys):
    src = document(tmp_path, BODY)
    assert cite([str(src), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["heading_found"]
    assert data["cited"] == data["bibliography"] == [1, 2]
    assert data["issues"] == []


def test_word_format_only_checks_the_bibliography(tmp_path, capsys):
    src = document(tmp_path, BODY)
    original = src.read_bytes()
    dst = tmp_path / "out.txt"
    assert lint([str(src), "--fix", "-o", str(dst)]) == 0
    fixed = dst.read_text(encoding="utf-8")
    assert fixed.startswith("[1] 张三") and fixed.endswith("2025.")
    assert "正文" not in fixed and "后文" not in fixed
    assert lint([str(src), "--fix", "-o", str(src)]) == 2
    assert src.read_bytes() == original
    assert "纯文本" in capsys.readouterr().err


def test_word_without_heading_is_not_fixed_as_a_reference_list(tmp_path, capsys):
    src = document(tmp_path, para("一篇尚未写完的文章。"))
    dst = tmp_path / "out.txt"
    assert lint([str(src), "--fix", "-o", str(dst)]) == 2
    assert "标题" in capsys.readouterr().err
    assert not dst.exists()


@pytest.mark.parametrize("command", [lint, cite])
def test_broken_word_file_has_a_readable_error(tmp_path, capsys, command):
    src = tmp_path / "broken.docx"
    src.write_bytes(b"this is not a document")
    assert command([str(src)]) == 2
    assert "Word" in capsys.readouterr().err


def test_auto_numbered_word_list_not_reported_as_missing_citations(tmp_path, capsys):
    auto = '<w:p><w:pPr><w:numPr><w:numId w:val="1"/></w:numPr></w:pPr><w:r><w:t>示例[J].</w:t></w:r></w:p>'
    src = document(tmp_path, para("见[1]。") + para("参考文献") + auto)
    assert cite([str(src)]) == 2
    assert "自动编号" in capsys.readouterr().err


def test_hidden_word_numbering_is_not_reported_as_a_citation_problem(tmp_path, capsys):
    src = document(tmp_path, para("见[1]。") + para("参考文献") + para("张三. 示例[J]."))
    assert cite([str(src)]) == 2
    assert "未读到文献编号" in capsys.readouterr().err
    assert lint([str(src)]) == 0


@pytest.mark.parametrize("end", ["附录A 数据", "附 录 1", "致 谢"])
def test_spaced_word_headings_and_appendices(tmp_path, end):
    from zh_cite_check.word import read_docx

    src = document(tmp_path, BODY.replace("参考文献", "参 考 文 献").replace("致谢", end))
    extracted = read_docx(src.read_bytes(), references_only=True)
    assert extracted.startswith("[1]") and extracted.endswith("2025")


def test_output_alias_cannot_overwrite_the_original_word_file(tmp_path):
    import os

    src = document(tmp_path, BODY)
    original = src.read_bytes()
    alias = tmp_path / "alias.txt"
    os.link(src, alias)
    assert lint([str(src), "--fix", "-o", str(alias)]) == 2
    assert src.read_bytes() == original


def test_reject_documents_with_a_doctype(tmp_path):
    from zh_cite_check.word import read_docx

    src = tmp_path / "custom.docx"
    with zipfile.ZipFile(src, "w") as z:
        z.writestr("word/document.xml", "<!DOCTYPE foo><foo/>".encode("utf-16"))
    with pytest.raises(ValueError, match="文档类型"):
        read_docx(src)
