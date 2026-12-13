"""Fenced examples are not part of a paper's references or source positions."""

import pytest

from zh_cite_check import check_text


@pytest.mark.parametrize("fence", ["```python", "~~~text"])
def test_example_heading_and_entries_do_not_hide_the_real_bibliography(fence):
    text = (
        f"{fence}\n参考文献\n[9] 示例文献\n{fence[:3]}\n"
        "结论见[1]。\n参考文献\n[1] 真正的文献。\n"
    )
    result = check_text(text)
    assert result.cited == result.bibliography == [1]
    assert not result.issues


def test_missing_number_position_after_fence_and_inline_code():
    text = (
        "前言\n```python\nprint('[2]')\n```\n"
        "参见 `[3]` 与[1]。\n参考文献\n"
    )
    result = check_text(text)
    assert result.cited == [1]
    assert [(i.rule_id, i.line, i.column) for i in result.issues] == [("E001", 5, 11)]


def test_shorter_or_annotated_fence_does_not_close_a_longer_block():
    text = (
        "````md\n```\n假引用[2]\n````text\n假引用[3]\n`````\n"
        "正文[1]。\n参考文献\n[1] 真文献\n"
    )
    assert not check_text(text).issues


def test_fenced_list_cannot_be_used_as_fallback_bibliography():
    result = check_text("结论见[1]。\n~~~\n[1] 仅为示例\n~~~\n")
    assert result.cited == [1]
    assert result.bibliography == []
    assert [i.rule_id for i in result.issues] == ["E001"]


def test_numbered_link_or_definition_is_not_a_fallback_bibliography():
    result = check_text("[8](https://example.com)\n[2]: https://example.org\n结论见[1]。")
    assert result.bibliography == []
    assert result.cited == [1]


def test_positions_across_many_markdown_links():
    line = "[link](https://example.com) 与 `[2]`\n"
    result = check_text(line * 1200 + "正文[1]。\n参考文献\n")
    assert [(i.line, i.column) for i in result.issues] == [(1201, 3)]
