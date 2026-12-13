"""High-level API: lint or fix a whole bibliography text."""

from __future__ import annotations

from .config import DEFAULT_CONFIG, Config
from .models import LintResult
from .parser import parse_bibliography
from .rules import ENTRY_CHECKS, ENTRY_FIXES, RULE_FIXES, check_numbering

# One rule's fix can expose work for a rule that runs earlier in the pipeline,
# so the pipeline is re-run until the text stops changing.
_MAX_FIX_PASSES = 5


def lint_text(text: str, config: Config = DEFAULT_CONFIG) -> LintResult:
    """Lint pasted bibliography text and return entries plus issues."""
    items = parse_bibliography(text)
    entries = [e for e in items if e.kind == "entry"]
    result = LintResult(entries=entries)
    for entry in entries:
        for check in ENTRY_CHECKS:
            result.issues.extend(check(entry, config))
    result.issues.extend(check_numbering(entries))
    result.issues.sort(key=lambda i: (i.line_no, i.rule_id))
    return result


def fix_entry_body(body: str, config: Config = DEFAULT_CONFIG, *, fix_rules=None) -> str:
    """Apply selected fixes in pipeline order until stable."""
    fixes = ENTRY_FIXES if fix_rules is None else [
        fix for code, fix in RULE_FIXES.items() if code in fix_rules
    ]
    for _ in range(_MAX_FIX_PASSES):
        fixed = body
        for fix in fixes:
            fixed = fix(fixed, config)
        if fixed == body:
            break
        body = fixed
    return body


def fix_text(text: str, config: Config = DEFAULT_CONFIG, *, fix_rules=None) -> tuple[str, LintResult]:
    """Return the fixed text and a lint result of what remains unfixed.

    Entry labels, section headings and blank-line spacing are preserved;
    wrapped entries are joined onto a single line, which is also what Word
    expects when pasting the list back.
    """
    items = parse_bibliography(text)
    if fix_rules is not None:
        # Preserve untouched entries verbatim, including indentation, blank lines and wraps.
        lines = text.splitlines(keepends=True)
        for idx in range(len(items) - 1, -1, -1):
            item = items[idx]
            if item.kind != "entry":
                continue
            body = fix_entry_body(item.body, config, fix_rules=fix_rules)
            if body == item.body:
                continue
            start = item.line_no - 1
            end = items[idx + 1].line_no - 1 if idx + 1 < len(items) else len(lines)
            while end > start + 1 and not lines[end - 1].strip():
                end -= 1
            original = lines[start]
            indent = original[:len(original) - len(original.lstrip())]
            label = item.label or ""
            after_label = original[len(indent) + len(label):].rstrip("\r\n")
            spaces = after_label[:len(after_label) - len(after_label.lstrip())]
            prefix = indent + label + spaces
            newline = lines[end - 1][len(lines[end - 1].rstrip("\r\n")):]
            lines[start:end] = [prefix + body + newline]
        fixed = "".join(lines)
        return fixed, lint_text(fixed, config)

    lines = []
    for item in items:
        lines.extend([""] * item.leading_blanks)
        if item.kind == "heading":
            lines.append(item.raw)
            continue
        prefix = f"{item.label} " if item.label else ""
        lines.append(f"{prefix}{fix_entry_body(item.body, config)}")
    fixed = "\n".join(lines)
    if text.endswith("\n") and fixed:
        fixed += "\n"
    return fixed, lint_text(fixed, config)
