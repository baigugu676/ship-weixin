"""回答质量评估：引用命中率、答案要点覆盖、拒答率，以及可选的 LLM/规则判分。

用法：
    .venv/bin/python tools/eval_answer.py                  # 只跑客观指标
    .venv/bin/python tools/eval_answer.py --judge          # 追加 LLM 判分（正确性/依据性）
    .venv/bin/python tools/eval_answer.py --rule           # 用要点覆盖率做规则打分（不调 LLM）
    .venv/bin/python tools/eval_answer.py --limit 8 --out data/eval/answer_eval.csv
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, List

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

BASE_URL = os.getenv("RAG_EVAL_BASE_URL", "http://127.0.0.1:8000")
JUDGE_FALLBACK_MODELS = [
    item.strip()
    for item in os.getenv(
        "RAG_EVAL_JUDGE_MODELS",
        "deepseek-ai/DeepSeek-V4.1-Flash-1017,Qwen/Qwen3.5-27B,ZhipuAI/GLM-5.2",
    ).split(",")
    if item.strip()
]

REFUSAL_MARKERS = ("没有给出", "未提供", "无法回答", "资料中没有", "无法确定", "未涉及")

JUDGE_PROMPT = """你是一名船舶设备故障诊断领域的评卷老师。请根据“参考答案要点”判断“模型回答”是否正确。
问题：{question}
参考答案要点：{ground_truth}
模型回答：{answer}

只输出一行 JSON，不要解释：
{{"correct": 1到5的整数, "grounded": true或false, "reason": "不超过30字"}}
correct 含义：5=要点齐全且无错误；4=主要要点齐、细节小瑕疵；3=部分要点；2=基本跑偏；1=错误或答非所问。
grounded：回答是否只依据资料、没有编造具体参数或步骤。
"""


def _post_json(url: str, payload: bytes, headers: Dict[str, str], timeout: int = 120) -> Dict:
    request = urllib.request.Request(url, data=payload, headers=headers)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def judge(question: str, ground_truth: str, answer: str, model: str, api_key: str, base_url: str) -> Dict:
    prompt = JUDGE_PROMPT.format(question=question, ground_truth=ground_truth, answer=answer[:1800])
    candidates = [model] + [item for item in JUDGE_FALLBACK_MODELS if item != model]
    last_error = ""
    for candidate in candidates:
        for attempt in range(2):
            payload = json.dumps(
                {
                    "model": candidate,
                    "messages": [{"role": "user", "content": prompt}],
                    "max_tokens": 200,
                    "temperature": 0.0,
                }
            ).encode("utf-8")
            headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
            try:
                data = _post_json(f"{base_url}/chat/completions", payload, headers)
                text = data["choices"][0]["message"]["content"]
                start = text.find("{")
                end = text.rfind("}")
                if start >= 0 and end > start:
                    parsed = json.loads(text[start : end + 1])
                    parsed["judge_model"] = candidate
                    return parsed
                last_error = "judge返回无法解析"
            except Exception as exc:  # pragma: no cover
                last_error = f"judge失败:{exc}"[:60]
                if "429" in str(exc) or "insufficient balance" in str(exc):
                    time.sleep(2 + attempt * 3)
                    continue
                break
    return {"correct": None, "grounded": None, "reason": last_error}


def rule_verdict(row: Dict) -> Dict:
    """规则打分：把要点覆盖率折算成 1-5 分，离线或模型欠费时也能出分。"""
    cover = float(row.get("term_cover") or 0.0)
    if cover >= 0.90:
        score = 5
    elif cover >= 0.75:
        score = 4
    elif cover >= 0.60:
        score = 3
    elif cover >= 0.40:
        score = 2
    else:
        score = 1
    if not int(row.get("citation_hit") or 0) and cover < 0.75:
        score = max(1, score - 1)
    if int(row.get("refused") or 0):
        score = min(score, 2)
    return {
        "correct": score,
        "grounded": bool(int(row.get("citation_hit") or 0)) and not int(row.get("refused") or 0),
        "judge_reason": f"rule:cover={cover:.2f}",
        "judge_model": "rule",
    }


def gold_chunks(item: Dict, chunks: List[Dict]) -> set:
    ids = set()
    for chunk in chunks:
        doc = str(chunk.get("doc_id") or chunk.get("doc") or "").split("::")[0]
        section = str(chunk.get("section") or "")
        text = str(chunk.get("text") or "")
        if doc == item["doc"] and item["section"] in section and all(term in text for term in item["terms"]):
            ids.add(chunk["chunk_id"])
    return ids


def ask(question: str, session_id: str) -> Dict:
    payload = json.dumps(
        {"question": question, "session_id": session_id, "use_kg": True, "use_llm": True}
    ).encode("utf-8")
    return _post_json(
        f"{BASE_URL}/rag/query",
        payload,
        {"Content-Type": "application/json"},
        timeout=300,
    )


def evaluate(items: List[Dict], chunks: List[Dict], use_judge: bool, workers: int,
             reuse: Dict[int, Dict] | None = None, rule_mode: bool = False) -> List[Dict]:
    api_key = (
        os.getenv("RAG_MODELSCOPE_API_KEY")
        or os.getenv("MODELSCOPE_API_KEY")
        or os.getenv("RAG_LLM_API_KEY")
        or os.getenv("RAG_LLM_KEY")
        or ""
    )
    base_url = (
        os.getenv("RAG_MODELSCOPE_BASE_URL")
        or os.getenv("RAG_LLM_API_BASE")
        or "https://api-inference.modelscope.cn/v1"
    ).rstrip("/")
    model = os.getenv("RAG_MODELSCOPE_MODEL") or os.getenv("RAG_LLM_MODEL") or "Qwen/Qwen3.8-Flash-Next"
    reuse = reuse or {}

    def one(item: Dict) -> Dict:
        gold_ids = gold_chunks(item, chunks)
        gold_texts = [
            str(chunk.get("text") or "")[:60]
            for chunk in chunks
            if chunk.get("chunk_id") in gold_ids
        ]
        reused = reuse.get(item["id"]) or {}
        data = None
        start = time.time()
        if reused.get("answer"):
            answer = reused["answer"]
            citations = []
            latency = float(reused.get("latency") or 0.0)
        else:
            try:
                data = ask(item["question"], f"eval-{item['id']}-{int(time.time())}")
                answer = str(data.get("answer") or "")
                citations = data.get("citations") or data.get("references") or []
            except Exception as exc:  # pragma: no cover
                return {
                    "id": item["id"],
                    "question": item["question"],
                    "error": f"{type(exc).__name__}: {exc}"[:160],
                }
            latency = time.time() - start

        cited_ids = set()
        for citation in citations:
            if isinstance(citation, dict):
                cited_ids.add(str(citation.get("chunk_id") or citation.get("doc_id") or ""))
        citation_hit = 1 if (gold_ids & cited_ids) else 0
        if not citation_hit and gold_texts:
            citation_hit = 1 if any(text and text in answer for text in gold_texts) else 0
        if not citation_hit and gold_ids:
            citation_hit = 1 if any(identifier.split("::")[-1] in answer for identifier in gold_ids) else 0

        covered = [term for term in item["terms"] if term in answer]
        row = {
            "id": item["id"],
            "question": item["question"],
            "citation_hit": citation_hit,
            "cited": len(citations) if data else int(reused.get("cited") or 0),
            "kg": len((data or {}).get("kg_triplets") or []) if data else int(reused.get("kg") or 0),
            "term_cover": round(len(covered) / max(len(item["terms"]), 1), 2),
            "answer_chars": len(answer),
            "refused": 1 if any(marker in answer for marker in REFUSAL_MARKERS) else 0,
            "latency": round(latency, 1),
            "answer": answer,
        }
        if rule_mode:
            row.update(rule_verdict(row))
        elif use_judge and api_key:
            verdict = judge(item["question"], item["ground_truth"], answer, model, api_key, base_url)
            row["correct"] = verdict.get("correct")
            row["grounded"] = verdict.get("grounded")
            row["judge_reason"] = verdict.get("reason")
        return row

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(one, items))


def summarize(rows: List[Dict]) -> None:
    ok = [row for row in rows if "error" not in row]
    total = max(len(ok), 1)
    print(f"题目数: {len(ok)}  失败: {len(rows) - len(ok)}")
    print(f"引用命中率(citation_hit): {sum(row['citation_hit'] for row in ok) / total:.3f}")
    print(f"要点覆盖率(term_cover) : {sum(row['term_cover'] for row in ok) / total:.3f}")
    print(f"拒答率(refused)        : {sum(row['refused'] for row in ok) / total:.3f}")
    print(f"平均耗时               : {sum(row['latency'] for row in ok) / total:.1f}s")
    print(f"平均答案长度           : {sum(row['answer_chars'] for row in ok) / total:.0f} 字")
    scored = [int(float(row["correct"])) for row in ok if row.get("correct") not in (None, "", "None")]
    if scored:
        print(f"判分均值(1-5)          : {sum(scored) / len(scored):.2f}  （样本 {len(scored)}）")
        print(f"≥4 分占比              : {sum(1 for item in scored if item >= 4) / len(scored):.3f}")
        grounded = [
            row for row in ok
            if row.get("correct") not in (None, "", "None") and str(row.get("grounded")).lower() in ("true", "1")
        ]
        print(f"依据性(grounded)占比   : {len(grounded) / len(scored):.3f}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--eval", default="test/eval_data/eval.json")
    parser.add_argument("--chunks", default="data/KG/chunks/chunks.json")
    parser.add_argument("--out", default="data/eval/answer_eval.csv")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--judge", action="store_true")
    parser.add_argument("--rule", action="store_true", help="用要点覆盖率做规则打分（不调 LLM）")
    parser.add_argument("--reuse", default="", help="复用已有 CSV 里的答案，只补判分")
    args = parser.parse_args()

    items = json.loads(Path(args.eval).read_text(encoding="utf-8"))
    chunks = json.loads(Path(args.chunks).read_text(encoding="utf-8"))
    if args.limit:
        items = items[: args.limit]

    reuse: Dict[int, Dict] = {}
    if args.reuse and Path(args.reuse).exists():
        with Path(args.reuse).open(encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                try:
                    reuse[int(row["id"])] = row
                except (KeyError, TypeError, ValueError):
                    continue

    rows = evaluate(items, chunks, args.judge, args.workers, reuse, rule_mode=args.rule)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "id", "question", "citation_hit", "cited", "kg", "term_cover", "answer_chars",
        "refused", "latency", "correct", "grounded", "judge_reason", "answer", "error",
    ]
    with out.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)

    summarize(rows)
    print(f"明细已写入: {out}")


if __name__ == "__main__":
    main()
