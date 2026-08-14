"""
run_experiment.py — THE CORE EXPERIMENT (three-store version).

Each variant gets its OWN persistent store, so you build each once and can re-run
any variant instantly. No rm -rf needed.

    none    — chunks only (baseline)              -> qdrant_none/
    text    — chunks + text-LLM enrichment        -> qdrant_text/
    vision  — chunks + vision enrichment (method)  -> qdrant_vision/

Run once per variant:
    python run_experiment.py none
    python run_experiment.py text
    python run_experiment.py vision

Then build the table:
    python make_results.py

SCORING:
  A golden question has a target (paper, page). A retrieval is a HIT if any retrieved
  chunk comes from that same paper+page. MRR uses the rank of the first correct chunk.
"""

import sys
import json
import os
from collections import defaultdict

from langchain_huggingface import HuggingFaceEmbeddings
from langchain_qdrant import QdrantVectorStore, RetrievalMode, FastEmbedSparse
from sentence_transformers import CrossEncoder

from ingestion import load_pages, make_chunks, load_formula_documents


GOLDEN = "data/draft_questions.json"

# variant -> the enrichment file layered on top of the shared chunks.
# 'none' is the baseline and layers nothing.
VARIANTS = {
    "none": None,
    "text": "enrichment/enriched_text.json",
    "vision": "enrichment/enriched_vision.json",
    "text_tables": "enrichment/enriched_text_tables.json",
    "vision_tables": "enrichment/enriched_vision_tables.json",
}

# ---- FROZEN retrieval config (same as retrieval.py) ----
DENSE_MODEL = "BAAI/bge-base-en-v1.5"
SPARSE_MODEL = "Qdrant/bm25"
RERANKER_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"
FETCH_K = 20
TOP_K = 3


def build_docs_for_variant(variant):
    """The document set that defines this variant — the ONLY thing that varies."""
    chunks = make_chunks(load_pages())
    if variant == "none":
        docs = chunks
    else:
        docs = chunks + load_formula_documents(VARIANTS[variant])

    print(f"variant '{variant}': {len(docs)} docs total")
    return docs


def get_store_for_variant(variant):
    """Build (or load) a store dedicated to this variant.

    Documents are only assembled when the store must actually be built — loading an
    existing store ignores them, and re-parsing 30 PDFs to throw the result away
    made every re-run needlessly slow.
    """
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant: {variant}")

    dense = HuggingFaceEmbeddings(model_name=DENSE_MODEL)
    sparse = FastEmbedSparse(model_name=SPARSE_MODEL)
    path = f"./qdrant_{variant}"
    collection = f"corpus_{variant}"

    if os.path.exists(path):
        print(f"loading saved store: {path}")
        store = QdrantVectorStore.from_existing_collection(
            embedding=dense, sparse_embedding=sparse,
            collection_name=collection, path=path,
            retrieval_mode=RetrievalMode.HYBRID,
        )
    else:
        print(f"building store: {path}")
        docs = build_docs_for_variant(variant)
        store = QdrantVectorStore.from_documents(
            docs, embedding=dense, sparse_embedding=sparse,
            path=path, collection_name=collection,
            retrieval_mode=RetrievalMode.HYBRID,
        )
    print("store ready")
    return store


def retrieve(query, store, reranker, fetch_k=FETCH_K, top_k=TOP_K):
    candidates = store.similarity_search(query, k=fetch_k)
    pairs = [(query, c.page_content) for c in candidates]
    scores = reranker.predict(pairs)
    ranked = sorted(zip(candidates, scores), key=lambda x: x[1], reverse=True)
    return [c for c, s in ranked[:top_k]]


def normalize_paper(name):
    return os.path.basename(str(name)).replace(".pdf", "").strip()


def page_matches(golden_page, chunk_page):
    try:
        g = int(golden_page)
        c = int(chunk_page)
    except (TypeError, ValueError):
        return False
    return c == g or c == g - 1     # tolerate 0- vs 1-indexing


def score_question(q, retrieved):
    target_paper = normalize_paper(q["paper"])
    for rank, chunk in enumerate(retrieved, 1):
        cp = normalize_paper(chunk.metadata.get("source", ""))
        cpage = chunk.metadata.get("page", chunk.metadata.get("page_label"))
        if cp == target_paper and page_matches(q["page"], cpage):
            return True, 1.0 / rank
    return False, 0.0


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in VARIANTS:
        print(f"usage: python run_experiment.py [{'|'.join(VARIANTS)}]")
        sys.exit(1)
    variant = sys.argv[1]

    with open(GOLDEN) as f:
        questions = json.load(f)

    store = get_store_for_variant(variant)
    reranker = CrossEncoder(RERANKER_MODEL)

    stats = defaultdict(lambda: {"n": 0, "hits": 0, "mrr_sum": 0.0})
    per_question = []

    print(f"\nrunning {len(questions)} questions for variant '{variant}'...\n")
    for i, q in enumerate(questions):
        retrieved = retrieve(q["question"], store, reranker)
        hit, rr = score_question(q, retrieved)
        for key in (q["type"], "ALL"):
            stats[key]["n"] += 1
            stats[key]["hits"] += int(hit)
            stats[key]["mrr_sum"] += rr
        # Per-question outcomes are what paired significance tests need; the
        # aggregates alone cannot recover the discordant pairs McNemar requires.
        per_question.append({
            "idx": i,
            "paper": q["paper"],
            "page": q["page"],
            "type": q["type"],
            "hit": bool(hit),
            "rr": round(rr, 4),
        })
        if (i + 1) % 20 == 0:
            print(f"  ...{i+1}/{len(questions)}")

    print(f"\n{'='*60}\n  RESULTS -- variant: {variant}\n{'='*60}")
    print(f"  {'TYPE':<14} {'N':>4} {'HIT RATE':>10} {'MRR':>8}")
    print(f"  {'-'*40}")
    results = {}
    for t in ["EASY_FORMULA", "HARD_FORMULA", "TABLE", "PROSE", "ALL"]:
        if t not in stats:
            continue
        s = stats[t]
        hr = s["hits"] / s["n"] if s["n"] else 0
        mrr = s["mrr_sum"] / s["n"] if s["n"] else 0
        print(f"  {t:<14} {s['n']:>4} {hr:>10.3f} {mrr:>8.3f}")
        results[t] = {"n": s["n"], "hit_rate": round(hr, 4), "mrr": round(mrr, 4)}
    print(f"{'='*60}")

    with open(f"results/results_{variant}.json", "w") as f:
        json.dump(results, f, indent=2)
    print(f"\nsaved -> results_{variant}.json")

    with open(f"results/results_{variant}_perq.json", "w") as f:
        json.dump(per_question, f, indent=2)
    print(f"saved -> results_{variant}_perq.json ({len(per_question)} questions)")


if __name__ == "__main__":
    main()