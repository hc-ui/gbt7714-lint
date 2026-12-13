"""Read visible DOCX body paragraphs without needing Word or external libraries."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile
from zlib import error as CompressionError

from .check import _bib_start_num, _locate_bibliography

_MAX_XML = 32 * 1024 * 1024
_WORD_NS = {
    "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "http://purl.oclc.org/ooxml/wordprocessingml/main",
}


def _paragraphs(data: bytes) -> tuple[list[str], set[int]]:
    """Collect final-view paragraphs (including table cells), ignoring deleted runs."""
    lines: list[str] = []
    numbered: set[int] = set()
    skip = 0
    chunks: list[str] = []
    auto = False
    ns = ""
    in_paragraph = False
    for event, node in ET.iterparse(BytesIO(data), events=("start", "end")):
        if not ns:
            ns = node.tag.partition("}")[0].lstrip("{")
            if ns not in _WORD_NS or node.tag != f"{{{ns}}}document":
                raise ValueError("无法识别 Word 正文结构")
        name = node.tag.removeprefix("{" + ns + "}")
        if event == "start":
            if skip or name in {"del", "moveFrom", "txbxContent", "pPrChange", "rPrChange"}:
                skip += 1
            elif name == "p":
                chunks, auto, in_paragraph = [], False, True
            elif in_paragraph and name == "numId":
                auto = node.get(f"{{{ns}}}val") != "0"
            continue
        if skip:
            skip -= 1
        elif in_paragraph:
            if name == "t":
                chunks.append(node.text or "")
            elif name in {"tab", "br", "cr"}:
                chunks.append(" ")
            elif name == "p":
                line = "".join(chunks).replace("\n", " ").replace("\r", " ")
                if auto and line.strip() and not _bib_start_num(line):
                    numbered.add(len(lines))
                lines.append(line)
                in_paragraph = False
        node.clear()
    return lines, numbered


def read_docx(source: bytes | Path, *, references_only: bool = False) -> str:
    """Extract the paper or the section between its references and the next known heading."""
    try:
        with ZipFile(BytesIO(source) if isinstance(source, bytes) else source) as doc:
            part = doc.getinfo("word/document.xml")
            if part.file_size > _MAX_XML:
                raise ValueError("Word 正文超过 32 MiB，请改用粘贴文本")
            xml = doc.read(part)
        if b"<!DOCTYPE" in xml.replace(b"\x00", b""):
            raise ValueError("不支持带文档类型声明的 Word 正文")
        lines, numbered = _paragraphs(xml)
    except (LookupError, BadZipFile, RuntimeError, CompressionError, EOFError, ET.ParseError) as exc:
        raise ValueError("无法读取 Word 文档，请确认文件完整且未加密，再另存为 .docx") from exc
    start, end, heading = _locate_bibliography(lines)
    if references_only:
        if not heading:
            raise ValueError("未找到独立的参考文献标题，请只粘贴文献列表，或在 Word 中单独一段写“参考文献”")
        lines = lines[start:end]
    elif heading and any(start <= i < end for i in numbered):
        raise ValueError("文献表包含 Word 自动编号，请从 Word 复制带编号的全文再核对")
    elif heading and not any(_bib_start_num(line) for line in lines[start:end]):
        raise ValueError("未读到文献编号。若使用了样式或自动编号，请复制带 [1] 等编号的全文再核对")
    text = "\n".join(lines).strip("\n")
    if not text.strip():
        raise ValueError("未读取到可检查的 Word 文本")
    return text
