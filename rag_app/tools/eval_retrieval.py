"""Retrieval evaluation harness (context recall) for the RAG corpus.

Usage:
    .venv/bin/python tools/eval_retrieval.py [--index data/index] [--top 24] \
        [--per-k 5] [--show]

Metric: the ground-truth string is split into CJK bigrams + latin/digit tokens
(content words). For each question we fuse the vector list and the BM25 list
(reciprocal-rank fusion, same weights as the retriever), then measure how much
of the ground-truth vocabulary appears in the concatenation of the top-k
chunks. This is recall of the evidence, not of the wording, so it does not
reward long chunks the way a per-chunk coverage score does.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Dict, List

from dotenv import load_dotenv

load_dotenv(".env")
sys.path.insert(0, ".")

from rag.bm25 import build_bm25  # noqa: E402
from rag.config import SETTINGS  # noqa: E402

CJK_RUN = re.compile(r"[\u4e00-\u9fff]+")
LATIN = re.compile(r"[a-z0-9]+")


def keywords(text: str) -> List[str]:
    words: List[str] = []
    for run in CJK_RUN.findall(text):
        if len(run) == 1:
            words.append(run)
        words.extend(run[i : i + 2] for i in range(len(run) - 1))
    words.extend(LATIN.findall(text.lower()))
    seen, out = set(), []
    for word in words:
        if word in seen:
            continue
        seen.add(word)
        out.append(word)
    return out


def recall(docs: List[str], words: List[str]) -> float:
    if not words:
        return 0.0
    blob = "\n".join(docs)
    return sum(1 for word in words if word in blob) / len(words)


def vector_rank(question: str, index_dir: str, top: int) -> List[str]:
    import chromadb
    from langchain_community.embeddings import HuggingFaceEmbeddings

    client = chromadb.PersistentClient(path=index_dir + "/chroma")
    collection = client.get_collection("rag_chunks")
    embedding = HuggingFaceEmbeddings(model_name=SETTINGS.embedding_model)
    vector = embedding.embed_query(question)
    result = collection.query(query_embeddings=[vector], n_results=top, include=["documents"])
    return list(result.get("documents", [[]])[0])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--chunks", default="data/KG/chunks/chunks.json")
    parser.add_argument("--eval", default="test/eval_data/eval.json")
    parser.add_argument("--index", default="data/index")
    parser.add_argument("--top", type=int, default=24)
    parser.add_argument("--per-k", type=int, default=5)
    parser.add_argument("--show", action="store_true")
    args = parser.parse_args()

    chunks = json.load(open(args.chunks, encoding="utf-8"))
    questions = json.load(open(args.eval, encoding="utf-8"))
    bm25 = build_bm25(chunks)
    bm25.k = args.top

    stats: Dict[int, float] = {1: 0.0, 3: 0.0, 5: 0.0}
    rows = []
    for item in questions:
        question = item["question"]
        words = keywords(item.get("ground_truth", ""))
        vec_docs = vector_rank(question, args.index, args.top)
        bm_docs = [d.page_content for d in bm25.invoke(question)[: args.top]]

        fused: Dict[str, float] = {}
        for rank, doc in enumerate(vec_docs, start=1):
            fused[doc] = fused.get(doc, 0.0) + SETTINGS.vector_weight / (60 + rank)
        for rank, doc in enumerate(bm_docs, start=1):
            fused[doc] = fused.get(doc, 0.0) + SETTINGS.bm25_weight / (60 + rank)
        ranked = [doc for doc, _ in sorted(fused.items(), key=lambda pair: -pair[1])]

        scores = {k: recall(ranked[:k], words) for k in stats}
        for k in stats:
            stats[k] += scores[k]
        rows.append((question, scores, ranked[0][:110].replace("\n", " | ")))

    total = len(questions)
    print(f"questions={total} chunks={len(chunks)}")
    for k in (1, 3, 5):
        print(f"recall@{k} = {stats[k] / total:.3f}")
    if args.show:
        for question, scores, top in rows:
            print(f"\n[{scores[1]:.2f}/{scores[3]:.2f}/{scores[5]:.2f}] {question}\n    {top}")


if __name__ == "__main__":
    main()
