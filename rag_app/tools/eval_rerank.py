"""评估 LLM 重排对召回的影响：融合 top-20 → 模型打分 → 取前 10。"""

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
    texts = [c["text"] for c in chunks]
    emb = HuggingFaceEmbeddings(model_name=SETTINGS.embedding_model)
    col = chromadb.PersistentClient(path="data/index/chroma").get_collection("rag_chunks")
    bm25 = build_bm25(chunks)
    bm25.k = 40

    evals = json.load(open("test/eval_data/eval.json", encoding="utf-8"))
    w_v = float(os.getenv("RAG_VECTOR_WEIGHT", "0.4"))
    w_b = float(os.getenv("RAG_BM25_WEIGHT", "0.6"))

    before = {1: [], 5: [], 10: []}
    after = {1: [], 5: [], 10: []}
    durations = []

    for item in evals:
        q = item["question"]
        gt = item.get("ground_truth", "")

        vec_docs = col.query(query_embeddings=[emb.embed_query(q)], n_results=24, include=["documents"])
        vec = vec_docs["documents"][0]
        bm = [d.page_content for d in bm25.invoke(q)[:24]]

        scores, by_text = {}, {}
        for rank, doc in enumerate(vec):
            scores[doc] = scores.get(doc, 0.0) + w_v / (60 + rank + 1)
            by_text[doc] = doc
        for rank, doc in enumerate(bm):
            scores[doc] = scores.get(doc, 0.0) + w_b / (60 + rank + 1)
            by_text[doc] = doc
        fused = sorted(scores.items(), key=lambda kv: -kv[1])[:20]
        cand = [Passage(doc_id=str(i), source="fused", text=text) for i, (text, _) in enumerate(fused)]

        def record(bucket, ranked_texts):
            for k in (1, 5, 10):
                covs = sorted((coverage(gt, t) for t in ranked_texts[:k]), reverse=True)
                bucket[k].append(covs[0] if covs else 0.0)

        record(before, [p.text for p in cand])

        started = time.time()
        reranked = rerank_passages(q, cand, top_k=10, clip=int(os.getenv("RAG_LLM_RERANK_CLIP", "360")))
        durations.append(time.time() - started)
        record(after, [p.text for p in reranked])

    def mean(values):
        return sum(values) / len(values) if values else 0.0

    print(f"questions={len(evals)}")
    for k in (1, 5, 10):
        print(f"before rerank @{k} = {mean(before[k]):.3f}   after @{k} = {mean(after[k]):.3f}")
    print(f"rerank avg latency = {mean(durations):.1f}s  max = {max(durations):.1f}s")


if __name__ == "__main__":
    main()
