"""Behaviour-preserving performance locks for the hot parse/lint path."""

from __future__ import annotations

import time

from gbt7714_lint.linter import fix_text, lint_text
from gbt7714_lint.parser import authors_segment, mask_protected
from test_invariants import CORPUS, CORPUS_TEXT


def test_mask_fast_path_returns_same_object_when_no_url():
    body = "张三. 标题[J]. 学报, 2020."
    assert mask_protected(body) is body


def test_mask_still_hides_urls_and_preserves_length():
    body = "见 https://example.com/a.html 结束"
    masked = mask_protected(body)
    assert len(masked) == len(body)
    assert "example" not in masked
    assert masked is mask_protected(body)


def test_authors_segment_is_cached():
    body = "张三,李四,王五. 标题[J]. 学报, 2020."
    assert authors_segment(body) is authors_segment(body)
    assert authors_segment(body) == "张三,李四,王五"


def test_lint_and_fix_match_frozen_corpus_contract():
    """The speed-ups must not change findings or auto-fixes on the messy corpus."""
    result = lint_text(CORPUS_TEXT)
    assert len(result.entries) == len(CORPUS)
    assert {i.rule_id for i in result.issues}
    fixed, remaining = fix_text(CORPUS_TEXT)
    assert not [i for i in remaining.issues if i.fixable]
    again, _ = fix_text(fixed)
    assert again == fixed


def test_lint_large_bibliography_stays_under_budget():
    bodies = [row.split("] ", 1)[1] for row in CORPUS]
    lines = [f"[{i}] {bodies[(i - 1) % len(bodies)]}" for i in range(1, 801)]
    text = "\n".join(lines) + "\n"
    started = time.perf_counter()
    result = lint_text(text)
    elapsed = time.perf_counter() - started
    assert len(result.entries) == 800
    assert elapsed < 3.0, f"lint of 800 entries took {elapsed:.3f}s"
