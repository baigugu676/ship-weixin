"""调参实验：BM25 权重 + 标题命中加权，看 recall 变化。"""

import json
import os
import re
import sys

sys.path.insert(0, os.getcwd())

from dotenv import load_dotenv

load_dotenv(".env")

from rag.config import SETTINGS
from rag.bm25 import build_bm25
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


def main():
    chunks = json.load(open("data/KG/chunks/chunks.json", encoding="utf-8"))
    texts = [c["text"] for c in chunks]
    sections = [str(c.get("section") or "") for c in chunks]
    emb = HuggingFaceEmbeddings(model_name=SETTINGS.embedding_model)
    col = chromadb.PersistentClient(path="data/index/chroma").get_collection("rag_chunks")
    bm25 = build_bm25(chunks)
    bm25.k = 60

    evals = json.load(open("test/eval_data/eval.json", encoding="utf-8"))
    index = {t: i for i, t in enumerate(texts)}

    cases = []
    for item in evals:
        q = item["question"]
        gt = item.get("ground_truth", "")
        vec = col.query(query_embeddings=[emb.embed_query(q)], n_results=40, include=["documents"])["documents"][0]
        bm = [d.page_content for d in bm25.invoke(q)[:40]]
        cases.append((q, keywords(gt), vec, bm))

    for w_b in (0.6, 0.75):
        for sec_boost in (0.0, 0.2):
            rec = {1: [], 3: [], 5: []}
            for q, want, vec, bm in cases:
                scores = {}
                for rank, doc in enumerate(vec):
                    scores[doc] = scores.get(doc, 0.0) + (1 - w_b) / (60 + rank + 1)
                for rank, doc in enumerate(bm):
                    scores[doc] = scores.get(doc, 0.0) + w_b / (60 + rank + 1)
                if sec_boost:
                    q_kw = keywords(q)
                    for doc in list(scores):
                        idx = index.get(doc)
                        if idx is None:
                            continue
                        sec_kw = keywords(sections[idx])
                        if sec_kw:
                            overlap = len(q_kw & sec_kw) / len(sec_kw)
                            scores[doc] += sec_boost * overlap
                ranked = [t for t, _ in sorted(scores.items(), key=lambda kv: -kv[1])[:10]]
                for k in (1, 3, 5):
                    got = set()
                    for t in ranked[:k]:
                        got |= keywords(t)
                    rec[k].append(len(want & got) / len(want) if want else 0.0)
            mean = lambda v: sum(v) / len(v)
            print(
                f"w_bm25={w_b} sec_boost={sec_boost}: @1={mean(rec[1]):.3f} @3={mean(rec[3]):.3f} @5={mean(rec[5]):.3f}",
                flush=True,
            )


if __name__ == "__main__":
    main()
