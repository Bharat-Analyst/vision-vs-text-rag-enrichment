# compare_embedders.py — does bge-base retrieve formulas better than MiniLM?
import shutil, os
from ingestion import load_pages, make_chunks
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_qdrant import QdrantVectorStore, RetrievalMode, FastEmbedSparse
from sentence_transformers import CrossEncoder

FORMULA_QUERIES = [
    "Adam optimizer update rule equation",
    "VAE loss function ELBO",
    "GAN minimax objective",
    "scaled dot-product attention formula",
    "positional encoding sine cosine formula",
    "multi-head attention concatenation formula",
    "KL divergence formula",
    "quaternion convolution formula",
]

def build_and_test(model_name, chunks, reranker):
    path = f"./_tmp_store_{model_name.split('/')[-1]}"
    if os.path.exists(path):
        shutil.rmtree(path)
    dense = HuggingFaceEmbeddings(model_name=model_name)
    sparse = FastEmbedSparse(model_name="Qdrant/bm25")
    store = QdrantVectorStore.from_documents(
        chunks, embedding=dense, sparse_embedding=sparse,
        path=path, collection_name="cmp", retrieval_mode=RetrievalMode.HYBRID)
    print(f"\n{'='*60}\nEMBEDDER: {model_name}\n{'='*60}")
    for q in FORMULA_QUERIES:
        cands = store.similarity_search(q, k=20)
        pairs = [(q, c.page_content) for c in cands]
        scores = reranker.predict(pairs)
        top = sorted(zip(cands, scores), key=lambda x: x[1], reverse=True)[0][0]
        print(f"\nQ: {q}")
        print(f"   [{top.metadata.get('source','?').split('/')[-1]}] {' '.join(top.page_content.split())[:160]}")
    shutil.rmtree(path)

if __name__ == "__main__":
    chunks = make_chunks(load_pages())
    reranker = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")
    build_and_test("all-MiniLM-L6-v2", chunks, reranker)
    build_and_test("BAAI/bge-base-en-v1.5", chunks, reranker)