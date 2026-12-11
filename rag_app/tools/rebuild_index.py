"""Rebuild the Chroma vector index from a chunks.json file.

Usage:
    .venv/bin/python tools/rebuild_index.py [--chunks data/KG/chunks/chunks.json] \
        [--index data/index] [--batch 64] [--fresh]
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time

from dotenv import load_dotenv

load_dotenv(".env")
sys.path.insert(0, os.getcwd())

from langchain_community.embeddings import HuggingFaceEmbeddings  # noqa: E402
from rag.config import SETTINGS  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--chunks", default="data/KG/chunks/chunks.json")
    parser.add_argument("--index", default="data/index")
    parser.add_argument("--batch", type=int, default=64)
    parser.add_argument("--fresh", action="store_true", help="delete the old chroma dir first")
    args = parser.parse_args()

    import chromadb

    chunks = json.load(open(args.chunks, encoding="utf-8"))
    chroma_dir = os.path.join(args.index, "chroma")
    if args.fresh and os.path.isdir(chroma_dir):
        backup = f"{chroma_dir}.bak-{time.strftime('%Y%m%d_%H%M%S')}"
        shutil.move(chroma_dir, backup)
        print(f"backup -> {backup}")
    os.makedirs(chroma_dir, exist_ok=True)

    client = chromadb.PersistentClient(path=chroma_dir)
    try:
        client.delete_collection("rag_chunks")
        print("dropped old collection")
    except Exception:
        pass
    collection = client.create_collection(
        name="rag_chunks", metadata={"hnsw:space": "cosine"}
    )

    embeddings = HuggingFaceEmbeddings(
        model_name=SETTINGS.embedding_model,
        model_kwargs={"device": "cpu"},
        encode_kwargs={"normalize_embeddings": True, "batch_size": 32},
    )

    started = time.time()
    for start in range(0, len(chunks), args.batch):
        batch = chunks[start:start + args.batch]
        texts = [chunk["text"] for chunk in batch]
        vectors = embeddings.embed_documents(texts)
        collection.add(
            ids=[chunk["chunk_id"] for chunk in batch],
            documents=texts,
            embeddings=vectors,
            metadatas=[
                {
                    "doc_id": chunk["doc_id"],
                    "source": chunk.get("source", ""),
                    "source_doc_id": chunk.get("source_doc_id", ""),
                    "chunk_index": chunk.get("chunk_index", -1),
                    "heading_context": chunk.get("heading", ""),
                    "domain": chunk.get("domain", ""),
                }
                for chunk in batch
            ],
        )
        done = min(start + args.batch, len(chunks))
        print(f"  {done}/{len(chunks)}", flush=True)
    print(f"indexed {collection.count()} chunks in {time.time() - started:.1f}s")


if __name__ == "__main__":
    main()
