"""Command-line interface: ``gbt7714-lint refs.txt [--fix] [--json]``."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from . import __version__
from .config import PUNCT_KEEP, PUNCT_STYLES, Config
from .linter import fix_text, lint_text
from .models import LintResult
from .report import render_json, render_text
from .rules import ALL_RULE_IDS

_ENCODINGS = ("utf-8-sig", "utf-8", "gbk")


def _decode(data: bytes) -> str:
    for encoding in _ENCODINGS:
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _read_clipboard() -> str:
    if sys.platform == "win32":
        completed = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", "Get-Clipboard -Raw"],
            capture_output=True,
            check=False,
        )
        if completed.returncode != 0:
            err = _decode(completed.stderr).strip() or "Get-Clipboard failed"
            raise OSError(err)
        return _decode(completed.stdout)
    for command in (
        ["pbpaste"],
        ["wl-paste"],
        ["xclip", "-selection", "clipboard", "-o"],
        ["xsel", "--clipboard", "--output"],
    ):
        try:
            completed = subprocess.run(command, capture_output=True, check=False)
        except OSError:
            continue
        if completed.returncode == 0:
            return _decode(completed.stdout)
    raise OSError("clipboard is not available on this system")


def _read_input(path_arg: str) -> tuple[str, str]:
    if path_arg == "-":
        buffer = getattr(sys.stdin, "buffer", None)
        if buffer is not None:
            return _decode(buffer.read()), "<stdin>"
        return sys.stdin.read(), "<stdin>"
    path = Path(path_arg)
    if path.suffix.lower() == ".docx":
        from zh_cite_check.word import read_docx
        return read_docx(path, references_only=True), str(path)
    if path.suffix.lower() in {".doc", ".docm"}:
        raise ValueError("请先将 Word 文档另存为 .docx")
    return _decode(path.read_bytes()), str(path)


def _write_fixed(text: str) -> None:
    buffer = getattr(sys.stdout, "buffer", None)
    if buffer is not None and not sys.stdout.isatty():
        buffer.write(text.encode("utf-8"))
        if not text.endswith("\n"):
            buffer.write(b"\n")
        buffer.flush()
    else:
        print(text)


def _parse_rule_list(raw: str, option: str) -> set:
    rules = {r.strip().upper() for r in raw.split(",") if r.strip()}
    if not rules:
        raise argparse.ArgumentTypeError(f"{option} 需要至少一条规则")
    unknown = rules - set(ALL_RULE_IDS)
    if unknown:
        raise argparse.ArgumentTypeError(
            f"{option} 含有未知规则：{'、'.join(sorted(unknown))}；"
            f"可用规则：{'、'.join(ALL_RULE_IDS)}"
        )
    return rules


def _filter_issues(result: LintResult, ignore: set, select: set) -> LintResult:
    if not ignore and not select:
        return result
    kept = [
        i for i in result.issues
        if i.rule_id not in ignore and (not select or i.rule_id in select)
    ]
    return LintResult(entries=result.entries, issues=kept)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, OSError):
            pass

    parser = argparse.ArgumentParser(
        prog="gbt7714-lint",
        description="检查参考文献列表是否符合 GB/T 7714—2025《信息与文献 参考文献著录规则》，并可自动修复常见问题。",
        epilog=(
            "示例：\n  gbt7714-lint refs.txt\n  gbt7714-lint --clip\n"
            "  gbt7714-lint refs.txt --fix -o refs_fixed.txt\n"
            f"可用规则：{'、'.join(ALL_RULE_IDS)}"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("input", nargs="?", help="文献文本或带独立参考文献标题的 .docx，使用 - 从标准输入读取")
    parser.add_argument("--clip", action="store_true", help="从系统剪贴板读取")
    parser.add_argument("--fix", action="store_true", help="自动修复可修复的问题")
    parser.add_argument("-o", "--output", help="修复结果输出到该文件")
    parser.add_argument("--json", action="store_true", help="以 JSON 格式输出检查结果")
    parser.add_argument("--ignore", metavar="规则", help="忽略这些规则，逗号分隔")
    parser.add_argument("--select", metavar="规则", help="只检查这些规则，逗号分隔")
    parser.add_argument(
        "--punct", choices=PUNCT_STYLES, default=PUNCT_KEEP,
        help="标点风格：keep 保留原有全角/半角；half 统一半角",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = parser.parse_args(argv)

    try:
        ignore = _parse_rule_list(args.ignore, "--ignore") if args.ignore is not None else set()
        select = _parse_rule_list(args.select, "--select") if args.select is not None else set()
    except argparse.ArgumentTypeError as exc:
        parser.error(str(exc))

    if args.clip:
        try:
            text, source_name = _read_clipboard(), "<clipboard>"
        except OSError as exc:
            print(f"无法读取剪贴板：{exc}", file=sys.stderr)
            return 2
    elif args.input:
        try:
            text, source_name = _read_input(args.input)
        except (OSError, ValueError) as exc:
            print(f"无法读取输入：{exc}", file=sys.stderr)
            return 2
    else:
        parser.error("请提供参考文献文件，或使用 --clip / -")

    if not text.strip():
        print("没有可检查的文本（文件或剪贴板是空的）。", file=sys.stderr)
        return 2

    config = Config(punct=args.punct)

    if args.fix:
        enabled = (select or set(ALL_RULE_IDS)) - ignore if select or ignore else None
        fixed, remaining = fix_text(text, config, fix_rules=enabled)
        remaining = _filter_issues(remaining, ignore, select)
        if args.output:
            out = Path(args.output)
            if out.suffix.lower() in {".docx", ".doc", ".docm"}:
                print("修复结果是纯文本，请将输出文件名改为 .txt，原 Word 文档保持不变。", file=sys.stderr)
                return 2
            try:
                if args.input and args.input != "-" and not args.clip:
                    source = Path(args.input)
                    target = out.resolve()
                    if source.suffix.lower() == ".docx" and (
                        target == source.resolve() or (target.exists() and source.samefile(target))
                    ):
                        print("输出指向原 Word 文档，请另选纯文本文件。", file=sys.stderr)
                        return 2
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(fixed.encode("utf-8"))
            except OSError as exc:
                print(f"无法写入输出：{exc}", file=sys.stderr)
                return 2
            print(f"已修复并写入 {args.output}", file=sys.stderr)
        else:
            _write_fixed(fixed)
        report = render_json(remaining, source_name) if args.json else render_text(remaining, source_name)
        print(report, file=sys.stderr)
        return 1 if remaining.error_count else 0

    result = _filter_issues(lint_text(text, config), ignore, select)
    print(render_json(result, source_name) if args.json else render_text(result, source_name))
    return 1 if result.error_count else 0


if __name__ == "__main__":
    sys.exit(main())
