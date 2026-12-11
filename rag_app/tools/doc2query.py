"""doc2query：给每个 chunk 生成「用户可能怎么问」，一起写进文本供检索命中。

动机：手册写的是「排烟呈黑色」，用户问的是「冒黑烟」；向量与 BM25 都吃这种
表述差异。给每块补 3 条自然提问后，同一段内容能被更多问法召回。

生成的问句追加在 chunk 文本末尾，用 SENTINEL 分隔：
- 检索（向量 + BM25）看得到；
- 生成答案前 generator.build_context_text 会把它切掉，不污染 prompt。

可断点续跑：进度写 doc2query.checkpoint.json，中断后重跑会跳过已处理块。

用法：
    cd /workspace/29project/rag_app
    .venv/bin/python tools/doc2query.py --limit 40 --batch 5      # 先试水
    .venv/bin/python tools/doc2query.py --batch 6                 # 全量
    .venv/bin/python tools/doc2query.py --reset                   # 从头重跑
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from typing import Dict, List

sys.path.insert(0, os.getcwd())
try:
    from dotenv import load_dotenv

    load_dotenv(".env")
except Exception:  # noqa: BLE001 - .env 不存在时用系统环境变量
    pass

SENTINEL = "[可能的问题]"

PROMPT = """你在做船舶设备手册的检索增强。请针对下面每段手册内容，写出用户最可能提出的中文问题（口语化、简短，站在船员/轮机员角度）。

{blocks}

要求：
- 每段生成 3 个不同角度的问题（故障现象 / 处置步骤 / 保养周期 各一个，视内容取舍）
- 问题里尽量出现该段的部件名、现象词，但不要照抄原句
- 只输出 JSON：{{"items": [{{"id": "<编号>", "questions": ["...", "...", "..."]}}]}}
- 不要解释，不要 markdown 代码块以外的文字"""

BLOCK = "编号：{cid}\n内容：{body}"


def load_chunks(path: str) -> List[dict]:
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, list):
        raise SystemExit(f"chunks 文件结构不是列表：{path}")
    return data


def strip_existing(text: str) -> str:
    index = text.find(SENTINEL)
    return text if index < 0 else text[:index].rstrip()


def apply_questions(chunk: dict, questions: List[str]) -> bool:
    clean = [re.sub(r"\s+", " ", str(q)).strip() for q in questions if str(q).strip()]
    clean = [q for q in clean if len(q) >= 4][:3]
    if not clean:
        return False
    base = strip_existing(str(chunk.get("text") or ""))
    chunk["text"] = f"{base}\n\n{SENTINEL} " + " / ".join(clean)
    return True


def build_prompt(batch: List[dict]) -> str:
    blocks = []
    for chunk in batch:
        body = strip_existing(str(chunk.get("text") or ""))
        blocks.append(BLOCK.format(cid=chunk["chunk_id"], body=body[:900]))
    return PROMPT.format(blocks="\n\n".join(blocks))


def call_model(prompt: str) -> dict:
    from rag.model import build_chat_llm

    llm = build_chat_llm(temperature=0.3, max_tokens=1200)
    for attr in ("request_timeout", "timeout"):
        if hasattr(llm, attr):
            setattr(llm, attr, 60)
    if hasattr(llm, "max_retries"):
        llm.max_retries = 1
    response = llm.invoke(prompt)
    text = str(getattr(response, "content", response))
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.MULTILINE).strip()
    text = re.sub(r"<think.*?</think>", "", text, flags=re.DOTALL | re.IGNORECASE).strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("模型没有返回 JSON")
    return json.loads(text[start : end + 1])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--chunks", default="data/KG/chunks/chunks.json")
    parser.add_argument("--checkpoint", default="data/KG/chunks/doc2query.checkpoint.json")
    parser.add_argument("--batch", type=int, default=5)
    parser.add_argument("--limit", type=int, default=0, help="只处理前 N 块，0 = 全部")
    parser.add_argument("--reset", action="store_true", help="忽略断点，从头处理")
    args = parser.parse_args()

    if not os.path.exists(args.chunks):
        print(f"找不到 {args.chunks}", file=sys.stderr)
        return 1

    chunks = load_chunks(args.chunks)
    done: Dict[str, List[str]] = {}
    if not args.reset and os.path.exists(args.checkpoint):
        with open(args.checkpoint, encoding="utf-8") as handle:
            done = json.load(handle).get("done", {})
        print(f"[resume] 已处理 {len(done)} 块")

    by_id = {c["chunk_id"]: c for c in chunks}
    for cid, questions in done.items():
        if cid in by_id:
            apply_questions(by_id[cid], questions)

    pending = [c for c in chunks if c["chunk_id"] not in done]
    if args.limit:
        pending = pending[: args.limit]
    print(f"待处理 {len(pending)} 块，批大小 {args.batch}")

    ok = fail = 0
    started = time.time()
    for offset in range(0, len(pending), args.batch):
        batch = pending[offset : offset + args.batch]
        try:
            payload = call_model(build_prompt(batch))
        except Exception as exc:
            fail += len(batch)
            print(f"[{offset + len(batch)}/{len(pending)}] 失败：{exc}")
            continue
        items = payload.get("items") or []
        produced = 0
        for item in items:
            cid = str(item.get("id") or "")
            questions = item.get("questions") or []
            if cid in by_id and apply_questions(by_id[cid], questions):
                done[cid] = questions
                produced += 1
        ok += produced
        with open(args.checkpoint, "w", encoding="utf-8") as handle:
            json.dump({"done": done}, handle, ensure_ascii=False)
        print(
            f"[{min(offset + args.batch, len(pending))}/{len(pending)}] "
            f"+{produced} 块，累计 {len(done)}，用时 {time.time() - started:.0f}s"
        )

    backup = args.chunks + ".bak_before_d2q"
    if not os.path.exists(backup):
        with open(args.chunks, encoding="utf-8") as src, open(backup, "w", encoding="utf-8") as dst:
            dst.write(src.read())
        print(f"原文件已备份到 {backup}")

    with open(args.chunks, "w", encoding="utf-8") as handle:
        json.dump(chunks, handle, ensure_ascii=False)
    print(f"写入完成：{len(chunks)} 块，其中 {len(done)} 块带扩展问句（成功 {ok} / 失败 {fail}）")
    print("下一步：.venv/bin/python tools/rebuild_index.py --fresh && 重启后端")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
