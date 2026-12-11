# -*- coding: utf-8 -*-
"""按 gold 段落评测召回：hit@k / MRR（gold = 文档 + 章节 + 关键词都命中的块）。
用法：.venv/bin/python tools/eval_gold.py [--eval test/eval_data/eval_v2.json]
"""
import argparse, json, sys, os
sys.path.insert(0, os.getcwd())
import chromadb
from dotenv import load_dotenv
load_dotenv(".env")
from rag.config import SETTINGS
from rag.bm25 import build_bm25
from langchain_community.embeddings import HuggingFaceEmbeddings

def doc_of(c):
    return c.get("doc_id", "").split("::")[0]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--eval", default="test/eval_data/eval_v2.json")
    ap.add_argument("--k", type=int, default=60)
    args = ap.parse_args()

    chunks = json.load(open("data/KG/chunks/chunks.json", encoding="utf-8"))
    by_id = {c["chunk_id"]: c for c in chunks}
    items = json.load(open(args.eval, encoding="utf-8"))

    gold = {}
    for it in items:
        ids = [c["chunk_id"] for c in chunks
               if doc_of(c) == it["doc"] and it["section"] in (c.get("section") or "")
               and all(t in c["text"] for t in it["terms"])]
        gold[it["id"]] = set(ids)

    emb = HuggingFaceEmbeddings(model_name=SETTINGS.embedding_model)
    col = chromadb.PersistentClient(path="data/index/chroma").get_collection("rag_chunks")
    bm25 = build_bm25(chunks); bm25.k = args.k

    wv, wb = SETTINGS.vector_weight, SETTINGS.bm25_weight
    ranks = []
    hits = {1: 0, 3: 0, 5: 0, 10: 0}
    for it in items:
        q = it["question"]
        scores = {}
        res = col.query(query_embeddings=[emb.embed_query(q)], n_results=args.k, include=[])
        for r, cid in enumerate(res["ids"][0]):
            scores[cid] = scores.get(cid, 0) + wv / (60 + r + 1)
        for r, doc in enumerate(bm25.invoke(q)):
            cid = doc.metadata.get("chunk_id")
            if not cid: continue
            scores[cid] = scores.get(cid, 0) + wb / (60 + r + 1)
        order = sorted(scores.items(), key=lambda kv: -kv[1])
        pos = next((i for i, (cid, _) in enumerate(order, 1) if cid in gold[it["id"]]), None)
        ranks.append(pos)
        for k in hits:
            if pos and pos <= k: hits[k] += 1
        flag = "OK " if pos and pos <= 5 else "   "
        print(f"{flag}{it['id']:2d} pos={pos if pos else '-':>3} | {q[:34]}")
    n = len(items)
    mrr = sum(1 / r for r in ranks if r) / n
    print(f"\nN={n}  " + "  ".join(f"hit@{k}={hits[k]/n:.3f}" for k in (1, 3, 5, 10)) + f"  MRR={mrr:.3f}")

if __name__ == "__main__":
    main()
