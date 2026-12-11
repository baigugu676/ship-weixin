"""扫描 LLM 重排的参数（候选数 / 截断长度），看召回与延迟的折中。"""

import json
import os
import re
import sys
import time

sys.path.insert(0, os.getcwd())

from dotenv import load_dotenv

load_dotenv(".env")

from rag.config import SETTINGS
from rag.bm25 import build_bm25
from rag.schema import Passage
from rag.llm_rerank import rerank_passages
import chromadb
from langchain_community.embeddings import HuggingFaceEmbeddings

CJK = re.compile(r"[\u4e00-\u9fff]+")
LATIN = re.compile(r"[a-z0-9]+")


def keywords(text):
    value = str(text or "").lower()
    terms = set()
    for run in CJK.findall(value):
        terms.update(run[i : i + 2] for i in range(max(1, len(run) - 1)))
        if len(run) == 1:
            terms.add(run)
    terms.update(LATIN.findall(value))
    return {t for t in terms if len(t) > 1 or t.isdigit()}


def coverage(gt, text):
    want = keywords(gt)
    if not want:
        return 0.0
    return len(want & keywords(text)) / len(want)


def main():
    chunks = json.load(open("data/KG/chunks/chunks.json", encoding="utf-8"))
    emb = HuggingFaceEmbeddings(model_name=SETTINGS.embedding_model)
    col = chromadb.PersistentClient(path="data/index/chroma").get_collection("rag_chunks")
    bm25 = build_bm25(chunks)
    bm25.k = 40

    evals = json.load(open("test/eval_data/eval.json", encoding="utf-8"))
    w_v = float(os.getenv("RAG_VECTOR_WEIGHT", "0.4"))
    w_b = float(os.getenv("RAG_BM25_WEIGHT", "0.6"))

    cases = []
    for item in evals:
        q = item["question"]
        gt = item.get("ground_truth", "")
        vec = col.query(query_embeddings=[emb.embed_query(q)], n_results=24, include=["documents"])["documents"][0]
        bm = [d.page_content for d in bm25.invoke(q)[:24]]
        scores = {}
        for rank, doc in enumerate(vec):
            scores[doc] = scores.get(doc, 0.0) + w_v / (60 + rank + 1)
        for rank, doc in enumerate(bm):
            scores[doc] = scores.get(doc, 0.0) + w_b / (60 + rank + 1)
        fused = [text for text, _ in sorted(scores.items(), key=lambda kv: -kv[1])[:24]]
        cases.append((q, gt, fused))

    configs = [(12, 200), (16, 240), (20, 360)]

    for count, clip in configs:
        rec = {1: [], 5: [], 10: []}
        durations = []
        for q, gt, fused in cases:
            cand = [
                Passage(doc_id=str(i), source="fused", text=text, score=1.0)
                for i, text in enumerate(fused[:count])
            ]
            started = time.time()
            ranked = rerank_passages(q, cand, top_k=10, clip=clip)
            durations.append(time.time() - started)
            texts = [p.text for p in ranked]
            for k in (1, 5, 10):
                covs = sorted((coverage(gt, t) for t in texts[:k]), reverse=True)
                rec[k].append(covs[0] if covs else 0.0)
        mean = lambda v: sum(v) / len(v) if v else 0.0
        print(
            f"cand={count} clip={clip}: @1={mean(rec[1]):.3f} @5={mean(rec[5]):.3f} @10={mean(rec[10]):.3f} "
            f"latency avg={mean(durations):.1f}s max={max(durations):.1f}s",
            flush=True,
        )


if __name__ == "__main__":
    main()
