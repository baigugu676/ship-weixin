"""Rebuild the RAG chunk corpus from data/docs.

The manuals are Markdown exported from PDFs: real text is ~190K chars, the rest
of the file size is base64 images, so chunk quality matters more than quantity.

Usage:
    .venv/bin/python tools/rebuild_chunks.py [--docs data/docs] \
        [--out data/KG/chunks/chunks.json] [--size 700] [--overlap 120] [--dry-run]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from typing import Dict, List

from langchain_text_splitters import RecursiveCharacterTextSplitter

IMAGE_RE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
PAGE_NO_RE = re.compile(r"^\s*(?:第\s*)?\d{1,4}\s*(?:页|/\s*\d+)?\s*$")
NAV_RE = re.compile(r"^\s*(?:目录|返回顶部|上一页|下一页)\s*$")
TOC_RE = re.compile(r"\.{5,}\s*\d*\s*$")
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)

SEPARATORS = ["\n\n", "\n", "。", "；", "！", "？", "，", " "]


TABLE_TAG_RE = re.compile(r"</?(?:table|tbody|thead|tr|td|th)[^>]*>", re.I)
BR_RE = re.compile(r"<br\s*/?>", re.I)


def clean_text(text: str) -> str:
    text = HTML_COMMENT_RE.sub("", text)
    text = IMAGE_RE.sub("", text)
    text = TABLE_TAG_RE.sub(" | ", text)
    text = BR_RE.sub(" ", text)
    lines: List[str] = []
    for raw in text.splitlines():
        line = raw.rstrip()
        stripped = line.strip()
        if not stripped:
            if lines and lines[-1]:
                lines.append("")
            continue
        if PAGE_NO_RE.match(stripped) or NAV_RE.match(stripped) or TOC_RE.search(stripped):
            continue
        lines.append(line.strip())
    return "\n".join(lines).strip()


def doc_title(name: str) -> str:
    return os.path.splitext(name)[0].strip()


HEADING_RE = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")


def split_sections(text: str) -> List[tuple[str, str]]:
    """Group the document into (heading_path, body) sections.

    Manuals are long and highly repetitive; a chunk without its section title
    ("#### 更换海水泵叶轮") is nearly unmatchable by both BM25 and the embedder.
    """
    sections: List[tuple[str, str]] = []
    stack: List[tuple[int, str]] = []
    body: List[str] = []

    def flush() -> None:
        joined = "\n".join(body).strip()
        if joined:
            sections.append((" › ".join(title for _, title in stack), joined))
        body.clear()

    for line in text.splitlines():
        match = HEADING_RE.match(line)
        if match:
            flush()
            level = len(match.group(1))
            title = match.group(2).strip()
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, title))
            continue
        body.append(line)
    flush()
    return sections


def is_junk(piece: str) -> bool:
    """Reject TOC residue and table-markup debris.

    The PDF exports leave目录 fragments behind: heading-only lines such as
    "禁 / 空 / 维" and rows of `<td>`. Such chunks match nothing but pollute
    retrieval, so we drop them instead of indexing noise.
    """
    lines = [line.strip() for line in piece.splitlines() if line.strip()]
    if not lines:
        return True
    tiny = sum(1 for line in lines if len(line) <= 2 and not line.isdigit())
    markup = sum(line.count("<td>") + line.count("</tr>") for line in lines)
    dots = sum(line.count("....") for line in lines)
    if tiny / len(lines) > 0.35:
        return True
    if markup > len(lines) / 2:
        return True
    if dots:
        return True
    return False


def build(docs_dir: str, size: int, overlap: int, min_len: int) -> List[dict]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=size, chunk_overlap=overlap, separators=SEPARATORS
    )
    chunks: List[dict] = []
    seen: set[str] = set()
    files = sorted(
        name for name in os.listdir(docs_dir) if name.lower().endswith((".md", ".txt"))
    )
    for name in files:
        path = os.path.join(docs_dir, name)
        with open(path, "r", encoding="utf-8", errors="ignore") as handle:
            text = clean_text(handle.read())
        if not text:
            continue
        title = doc_title(name)
        index = 0
        for heading, body_text in split_sections(text):
            for piece in splitter.split_text(body_text):
                piece = re.sub(r"\n{3,}", "\n\n", piece).strip()
                if len(piece) < min_len or is_junk(piece):
                    continue
                key = hashlib.sha1(re.sub(r"\s+", "", piece).encode("utf-8")).hexdigest()
                if key in seen:
                    continue
                seen.add(key)
                header = f"《{title}》" + (f" › {heading}" if heading else "")
                body = f"{header}\n{piece}"
                chunk_id = f"{title}::chunk_{index}"
                chunks.append(
                    {
                        "doc_id": chunk_id,
                        "chunk_id": chunk_id,
                        "chunk_index": index,
                        "text": body,
                        "source": name,
                        "section": heading,
                        "char_count": len(body),
                    }
                )
                index += 1
    return chunks


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--docs", default="data/docs")
    parser.add_argument("--out", default="data/KG/chunks/chunks.json")
    parser.add_argument("--size", type=int, default=700)
    parser.add_argument("--overlap", type=int, default=120)
    parser.add_argument("--min-len", type=int, default=100)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    chunks = build(args.docs, args.size, args.overlap, args.min_len)
    total = sum(chunk["char_count"] for chunk in chunks)
    per_source: Dict[str, int] = {}
    for chunk in chunks:
        per_source[chunk["source"]] = per_source.get(chunk["source"], 0) + 1
    print(f"chunks={len(chunks)} chars={total} avg={total // max(1, len(chunks))}")
    for source, count in sorted(per_source.items(), key=lambda item: -item[1]):
        print(f"  {count:6d}  {source}")
    if args.dry_run:
        return
    backup = args.out + ".bak"
    if os.path.exists(args.out) and not os.path.exists(backup):
        os.replace(args.out, backup)
        print(f"backup -> {backup}")
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(chunks, handle, ensure_ascii=False)
    print(f"written -> {args.out}")


if __name__ == "__main__":
    main()
