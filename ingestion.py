"""
ingestion.py — load papers, chunk them, and load formula enrichments.

FROZEN CONFIG for the study (identical across all three variants):
    chunk_size    = 800 characters
    chunk_overlap = 150 characters

Two things this module produces:
  1. make_chunks()          → the regular text chunks from the papers
  2. load_formula_documents() → standalone formula documents (the vision enrichment),
                                keyed by source+page so they survive re-chunking
"""

import glob
import json
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.document_loaders import PyPDFLoader


# ---- FROZEN chunking config ----
CHUNK_SIZE = 800
CHUNK_OVERLAP = 150
CORPUS_DIR = "corpus"


def load_pages(folder=CORPUS_DIR):
    """Load every PDF in the corpus folder into a list of pages."""
    paths = sorted(glob.glob(f"{folder}/*.pdf"))
    if not paths:
        raise FileNotFoundError(f"No PDFs in '{folder}/'. Add some first.")

    pages = []
    for path in paths:
        loaded = PyPDFLoader(path).load()
        pages.extend(loaded)
        print(f"  loaded {path} ({len(loaded)} pages)")
    return pages


def make_chunks(pages):
    """Split pages into overlapping chunks (frozen config: 800/150)."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
    )
    chunks = splitter.split_documents(pages)
    print(f"  {len(chunks)} chunks (size={CHUNK_SIZE}, overlap={CHUNK_OVERLAP})")
    return chunks


def load_formula_documents(enrichment_file="enrichment/enriched_vision.json"):
    """Turn each extracted formula into its own retrievable Document.

    Keyed by source + page rather than a chunk index, so re-chunking or adding a
    paper can't silently remap a formula onto unrelated text. The explanation leads
    the content because that is what a natural-language question matches against;
    the LaTeX rides along for the answering model to quote.
    """
    try:
        with open(enrichment_file) as f:
            records = json.load(f)
    except FileNotFoundError:
        print(f"no {enrichment_file} — run enrich.py first (skipping formulas)")
        return []
    except json.JSONDecodeError as e:
        print(f"{enrichment_file} is not valid JSON ({e}) — skipping formulas")
        return []

    if not records:
        print(f"{enrichment_file} is empty — did enrich.py fail?")
        return []

    docs = []
    for r in records:
        explanation = r.get("explanation", "")
        latex = r.get("latex", "")
        if not (explanation or latex):
            continue
        docs.append(Document(
            page_content="\n\n".join(p for p in (explanation, latex) if p),
            metadata={
                "source": r["source"],
                "page": r["page"],
                "page_label": str(r["page"]),   # generation.py cites this
                "type": "formula",
                "latex": latex,
            },
        ))

    print(f"  {len(docs)} formula documents")
    return docs


# quick self-test
if __name__ == "__main__":
    pages = load_pages()
    chunks = make_chunks(pages)
    print(f"\ntotal: {len(pages)} pages -> {len(chunks)} chunks")
    print("sample chunk:", chunks[0].page_content[:200])