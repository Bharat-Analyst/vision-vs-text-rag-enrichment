"""
retrieval.py — hybrid retrieval (dense + sparse) with cross-encoder reranking.

FROZEN CONFIG for the study (identical across all three variants):
    dense embedding = BAAI/bge-base-en-v1.5   (768 dims, 512-token window)
    sparse          = Qdrant/bm25
    reranker        = cross-encoder/ms-marco-MiniLM-L-6-v2
    retrieval       = HYBRID, fetch_k=20, top_k=3

Two stages:
  1. hybrid search  → dense (semantic) + sparse (BM25), fused → fetch_k candidates
  2. rerank         → cross-encoder rescores → keep top_k
"""

import os
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_qdrant import QdrantVectorStore, RetrievalMode, FastEmbedSparse
from sentence_transformers import CrossEncoder


# ---- FROZEN retrieval config ----
DENSE_MODEL = "BAAI/bge-base-en-v1.5"                      # upgraded from all-MiniLM-L6-v2
SPARSE_MODEL = "Qdrant/bm25"
RERANKER_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"
FETCH_K = 20
TOP_K = 3

QDRANT_PATH = "./qdrant_storage"
COLLECTION = "corpus"


def get_store(docs=None):
    """Build the hybrid store on first run (slow), load it from disk after (fast).

    Pass the combined documents (chunks + formula docs) on the first build.
    """
    dense = HuggingFaceEmbeddings(model_name=DENSE_MODEL)
    sparse = FastEmbedSparse(model_name=SPARSE_MODEL)

    if os.path.exists(QDRANT_PATH):
        print("loading saved store...")
        store = QdrantVectorStore.from_existing_collection(
            embedding=dense,
            sparse_embedding=sparse,
            collection_name=COLLECTION,
            path=QDRANT_PATH,
            retrieval_mode=RetrievalMode.HYBRID,
        )
    else:
        print("building store (first time)...")
        store = QdrantVectorStore.from_documents(
            docs,
            embedding=dense,
            sparse_embedding=sparse,
            path=QDRANT_PATH,
            collection_name=COLLECTION,
            retrieval_mode=RetrievalMode.HYBRID,
        )
    print("store ready")
    return store


def load_reranker():
    """Load the cross-encoder reranker."""
    return CrossEncoder(RERANKER_MODEL)


def retrieve(query, store, reranker, fetch_k=FETCH_K, top_k=TOP_K):
    """Hybrid retrieve fetch_k candidates, then cross-encoder rerank to top_k."""
    # stage 1: wide hybrid retrieval
    candidates = store.similarity_search(query, k=fetch_k)

    # stage 2: rerank
    pairs = [(query, c.page_content) for c in candidates]
    scores = reranker.predict(pairs)
    ranked = sorted(zip(candidates, scores), key=lambda x: x[1], reverse=True)
    return [c for c, s in ranked[:top_k]]