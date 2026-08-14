import shutil, os
from ingestion import load_pages, make_chunks
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_qdrant import QdrantVectorStore, RetrievalMode, FastEmbedSparse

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

def build_and_test(model_name, chunks):
    path = f"./_tmp_store_{model_name.split('/')[-1]}"
    if os.path.exists(path):
        shutil.rmtree(path)
    dense = HuggingFaceEmbeddings(model_name=model_name)
    sparse = FastEmbedSparse(model_name="Qdrant/bm25")
    store = QdrantVectorStore.from_documents(
        chunks, embedding=dense, sparse_embedding=sparse,
        path=path, collection_name="cmp", retrieval_mode=RetrievalMode.HYBRID)

    print(f"\n{'='*60}\nEMBEDDER: {model_name}  (NO RERANKER)\n{'='*60}")
    for q in FORMULA_QUERIES:
        # take the RAW top result from hybrid search — no reranking
        top = store.similarity_search(q, k=1)[0]
        src = top.metadata.get('source','?').split('/')[-1]
        print(f"\nQ: {q}")
        print(f"   [{src}] {' '.join(top.page_content.split())[:160]}")
    shutil.rmtree(path)

if __name__ == "__main__":
    chunks = make_chunks(load_pages())
    build_and_test("all-MiniLM-L6-v2", chunks)
    build_and_test("BAAI/bge-base-en-v1.5", chunks)