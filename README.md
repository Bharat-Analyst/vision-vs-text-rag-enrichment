# Does vision-based enrichment improve RAG retrieval over scientific papers?

A controlled ablation over 30 formula- and table-rich arXiv papers, testing whether
reading formulas and tables off the **page image** with a vision model beats simply
re-reading the **extracted text** with the same model.

> **Answer: enrichment works, but vision does not beat text.**
> Enriching tables lifts table retrieval by +20 points (0.400 → 0.600, McNemar
> p = 0.016). Enriching formulas lifts hard-formula retrieval by +8.7 points
> (p = 0.125, not significant). In **both** experiments the vision arm and the text
> arm land on **exactly the same hit rate** — the expensive vision pass bought nothing.

## What is this?

An empirical study isolating whether vision-based enrichment improves retrieval in
scientific-paper RAG. Two interventions (formulas, tables) are each tested in three
arms — no enrichment / text-LLM enrichment / vision enrichment — with everything else
held fixed: same corpus, same chunking, same embedder, same reranker, same enrichment
model, same page set, same 180-question golden set. Built as a learning and research
project; the code is small, the pipeline is reproducible, and the negative result is
reported as prominently as the positive one.

**The technique is not novel.** Using a VLM to describe formulas and tables for
retrieval is already industry practice (NVIDIA's Nemotron/Kosmos scientific pipeline,
the open-source RAG-Anything framework), and "natural-language descriptions embed
better than raw LaTeX" is established. What this repo adds is a clean, reproducible
**controlled ablation** that isolates the vision-vs-text question, complete treatment
coverage, paired significance testing, and an honest report of where the effect is
real, where it is merely suggestive, and where it is absent.

## Results

180 golden questions, identical set for every arm. Both experiments share the `none`
baseline. Full table in [`results/final_results_table.txt`](results/final_results_table.txt).

### Experiment 1 — formula enrichment (54 pages)

| Type | n | none | text | vision |
|---|---:|---|---|---|
| EASY_FORMULA | 24 | 0.625 | 0.625 | 0.667 |
| **HARD_FORMULA** *(targeted)* | 46 | 0.674 | **0.761** | **0.761** |
| TABLE | 35 | 0.400 | 0.429 | 0.400 |
| PROSE *(control)* | 75 | 0.440 | 0.440 | 0.427 |
| ALL | 180 | 0.517 | 0.544 | 0.539 |

### Experiment 2 — table enrichment (31 pages)

| Type | n | none | text_tables | vision_tables |
|---|---:|---|---|---|
| EASY_FORMULA | 24 | 0.625 | 0.625 | 0.625 |
| HARD_FORMULA | 46 | 0.674 | 0.674 | 0.674 |
| **TABLE** *(targeted)* | 35 | 0.400 | **0.600** | **0.600** |
| PROSE *(control)* | 75 | 0.440 | 0.440 | 0.427 |
| ALL | 180 | 0.517 | 0.556 | 0.550 |

Four things to read from this:

1. **Enrichment moves exactly the questions it targets.** Table enrichment takes
   TABLE from 0.400 to 0.600 — +7 questions of 35, the study's largest effect — while
   leaving EASY_FORMULA and HARD_FORMULA *bit-for-bit unchanged* (b = 0, c = 0). Formula
   enrichment takes HARD_FORMULA from 0.674 to 0.761 (+4 of 46). Each intervention is
   inert on the other's question type, which is what a working mechanism looks like.
2. **Vision does not beat text — in either experiment.** The arms tie on the targeted
   type both times (0.761 vs 0.761; 0.600 vs 0.600), with McNemar p = 1.000 overall in
   both. The premise motivating the whole approach — that only a vision model can
   recover content that text extraction has destroyed — is not supported here.
3. **Tables are the more retrievable target.** A +0.200 effect that reaches
   significance, against +0.087 that does not. Table structure survives text extraction
   poorly, but is apparently easier for the model to reconstruct and describe than
   dense mathematical notation.
4. **The controls behave.** PROSE, never enriched in either experiment, moves by at
   most one question in any arm.

## Significance

Every variant answers the identical question set, so the arms are paired and the
correct test is exact McNemar over the discordant questions. Full output in
[`results/significance_report.txt`](results/significance_report.txt); regenerate with
`python analyze_significance.py`.

| Comparison | type | Δ | b | c | McNemar p |
|---|---|---|---|---|---|
| none → text_tables | TABLE | **+0.200** | 0 | 7 | **0.016** ✱ |
| none → vision_tables | TABLE | **+0.200** | 0 | 7 | **0.016** ✱ |
| none → text_tables | ALL | +0.039 | 0 | 7 | **0.016** ✱ |
| none → vision_tables | ALL | +0.033 | 1 | 7 | 0.070 |
| none → text | HARD_FORMULA | +0.087 | 0 | 4 | 0.125 |
| none → vision | HARD_FORMULA | +0.087 | 0 | 4 | 0.125 |
| none → text | ALL | +0.028 | 2 | 7 | 0.180 |
| none → vision | ALL | +0.022 | 1 | 5 | 0.219 |
| **text → vision** | ALL | −0.006 | 3 | 2 | **1.000** |
| **text_tables → vision_tables** | ALL | −0.006 | 2 | 1 | **1.000** |

`b` = questions the first arm won and the second lost; `c` = the reverse. Only
discordant questions carry evidence, which is why p can be large even when the
hit-rate gap looks sizeable.

**What is established:** table enrichment helps (p = 0.016), and **vision offers no
advantage over text** (p = 1.000, twice, on independent interventions). The
vision-vs-text null is the best-supported result in the study — not a failure to
detect a difference, but two independent replications of "no meaningful difference,"
with the arms trading 3 losses for 2 wins and 2 for 1 across 180 questions.

**What is not established:** formula enrichment. At p = 0.125 with 4 clean wins and no
losses it is directionally right and suggestive, but underpowered — it would need
roughly six discordant wins to cross 0.05.

Restricting to the questions whose target page was actually enriched — a restriction
defined by treatment coverage, never by outcome — gives the honest denominator:

| | restricted n | none | arm | Δ | p |
|---|---:|---|---|---|---|
| none → vision_tables | 39 | 0.410 | 0.590 | +0.179 | 0.016 |
| none → text_tables | 39 | 0.410 | 0.590 | +0.179 | 0.016 |
| none → vision | 86 | 0.570 | 0.628 | +0.058 | 0.063 |
| none → text | 86 | 0.570 | 0.628 | +0.058 | 0.125 |

Same flips, smaller denominator; the p-values barely move because the discordant pairs
are identical either way.

## Method

- **Corpus** — 30 formula/table-rich arXiv papers spanning ML, optimization theory,
  stochastic PDEs, differential geometry, and fluid dynamics. See
  [`corpus.md`](corpus.md); PDFs are not committed.
- **Chunking** — `RecursiveCharacterTextSplitter`, 800 chars, 150 overlap, frozen
  across all variants.
- **Embedding** — `BAAI/bge-base-en-v1.5` (768-dim).
- **Retrieval** — hybrid dense + BM25 via Qdrant, `fetch_k=20`, reranked with
  `cross-encoder/ms-marco-MiniLM-L-6-v2` to `top_k=3`.
- **Enrichment** — `google/gemini-2.5-flash` extracts formulas or tables as
  `{latex, explanation}` records, either from the page rendered at 150 DPI (**vision**)
  or from the PDF text layer (**text**). Each record becomes a standalone retrievable
  document keyed by `source + page`, explanation first (that is what a natural-language
  question matches), LaTeX alongside for citation.
- **Golden set** — 180 AI-generated, human-reviewable questions across 4 types, each
  with a target `(paper, page)`.
- **Scoring** — a hit if any top-3 chunk comes from the target paper *and* page. MRR
  uses the rank of the first correct chunk.

### What makes this comparison valid

- **Same model on both arms.** One model performs both the vision and the text
  extraction. If the arms used different models, a win for vision could just mean
  "vision's model is better" — not a statement about input modality.
- **Same pages on both arms.** Jaccard overlap **1.00** in both experiments.
- **Complete coverage.** 54/54 formula pages and 31/31 table pages settled in every
  arm — **zero failures, zero empty results** — verified in `enrichment_log_*.json`
  and auditable with `python audit_coverage.py`. Vision produced 332 formula and 45
  table records; text produced 358 and 44.
- **Only the document set differs.** `none` indexes chunks alone; each arm adds its own
  enrichment documents. The `none` baseline reproduces byte-for-byte across runs, which
  is the control confirming nothing else drifted.

## What changed from the pilot

An earlier run ([`pilot_v1/`](pilot_v1/)) reported "vision helps where text does not."
**That conclusion was an artifact and does not survive a clean experiment.**

| | pilot | this run |
|---|---|---|
| none | 0.517 | 0.517 |
| text | 0.522 | **0.544** |
| vision | 0.544 | 0.539 |
| formula-page coverage | 19/54 (35%) | **54/54 (100%)** |
| arms cover same pages | no (Jaccard 0.29) | **yes (1.00)** |
| same model both arms | no (qwen vs llama) | **yes** |
| tables enriched | no | **yes (31/31)** |

Vision barely moved. **Text nearly quadrupled its gain**, because the pilot's text arm
was crippled rather than ineffective: a third of the coverage, a different and weaker
model, and a largely disjoint page set. The pilot's central claim was an artifact of
those three defects, not a property of text enrichment.

The pilot's coverage collapse had a specific cause: the enrichment script caught rate
limits, slept, and advanced to the next page *without recording anything*, so a
throttled run marched through the page list producing nothing while looking healthy.
Failures left no trace, making "this page has no formulas" indistinguishable from "the
call failed." Both are fixed — every attempt is now logged with a status.

Because this run changed the model *and* the coverage *and* the page matching, it is
reported as a fresh study rather than an incremental improvement. The pilot is retained
only as a record of what the earlier artifacts looked like.

## Repo structure

```
.
├── README.md                     this file — results and conclusions
├── PLAN.md / todo.md             research strategy and remaining-work checklist
├── corpus.md                     the 30 papers, arXiv IDs, and a download script
├── requirements.txt              pinned dependencies
├── LICENSE                       MIT (code only; corpus PDFs belong to their authors)
│
├── ingestion.py                  load PDFs → 800/150 chunks; build enrichment documents
├── retrieval.py                  reference hybrid-retrieval config
├── pages_to_enrich.py            select target pages (--formula-questions-only / --tables-only)
├── enrich.py                     formula/table extraction; multi-provider; attempt logging
├── run_experiment.py             THE EXPERIMENT — build/load a store, score 180 questions
├── make_results.py               combine variants into the final tables
├── analyze_significance.py       exact McNemar, bootstrap CIs, coverage-restricted effect
├── audit_coverage.py             coverage, arm matching, treatable-question counts
├── run_pipeline.sh               unattended resumable driver for the whole study
├── embedder_comparison*.py       side ablations: MiniLM vs bge-base, reranker on/off
│
├── data/
│   ├── draft_questions.json      golden set — 180 questions with target (paper, page)
│   └── pages_to_enrich.json      the page selection from the last selection run
│
├── enrichment/
│   ├── enriched_{text,vision}.json               formula records per arm
│   ├── enriched_{text,vision}_tables.json        table records per arm
│   └── enrichment_log_*.json                     per-page attempt status — coverage evidence
│
├── results/
│   ├── results_<variant>.json         aggregate hit rate + MRR
│   ├── results_<variant>_perq.json    per-question outcomes — required for paired tests
│   ├── final_results_table.txt        headline tables, both experiments
│   └── significance_report.txt        McNemar + CIs + restricted analysis
│
├── pilot_v1/                     the earlier, flawed run, kept for comparison
├── corpus/                       30 arXiv PDFs — NOT committed, see corpus.md
└── qdrant_*/                     per-variant vector stores — NOT committed, rebuilt on demand
```

## How to reproduce

```bash
pip install -r requirements.txt
export OPENROUTER_API_KEY="..."       # or GEMINI_API_KEY / GROQ_API_KEY

# --- experiment 1: formulas ---
python pages_to_enrich.py --formula-questions-only   # 54 pages
python enrich.py vision                              # → enrichment/enriched_vision.json
python enrich.py text                                # same pages, same model

# --- experiment 2: tables ---
python pages_to_enrich.py --tables-only              # 31 pages
python enrich.py vision --content tables       # → enrichment/enriched_vision_tables.json
python enrich.py text   --content tables

python audit_coverage.py                             # verify coverage and arm matching

for v in none text vision text_tables vision_tables; do
  python run_experiment.py $v
done

python make_results.py                               # → results/final_results_table.txt
python analyze_significance.py                       # → results/significance_report.txt
```

Or run `./run_pipeline.sh`, which does all of the above, is resumable, skips work
already done, and stops when complete.

Notes:

- Place corpus PDFs in `corpus/` first; filenames must match `data/draft_questions.json`.
- Provider is selectable via `VISION_PROVIDER` / `TEXT_PROVIDER`
  (`openrouter` | `gemini` | `groq`). **Keep both arms on the same model** or the
  comparison stops being about modality.
- Retrieval is deterministic — re-running a variant against an existing store
  reproduces its results file exactly.
- Enrichment cost about **$0.45** for all 170 pages at `gemini-2.5-flash` rates. Free
  tiers are not viable: Groq caps at 200K tokens/day, Gemini's free tier at 20
  requests/day per model, and OpenRouter's free vision endpoints time out.

## Limitations

1. **Only one comparison reaches p < 0.05.** Table enrichment does (p = 0.016);
   formula enrichment does not (p = 0.125). The overall effects rest on 5–7 flipped
   questions out of 180.
2. **The null is better supported than the positive results.** text-vs-vision at
   p = 1.000, replicated on two independent interventions, is the study's firmest
   finding. Treat "enrichment helps formulas" as suggestive only.
3. **No multiple-comparison correction.** Ten comparisons are reported; the two
   significant ones sit at p = 0.016, which would not survive a strict Bonferroni
   adjustment across that family. They are pre-specified targeted cells rather than a
   fishing expedition, but the caveat is real.
4. **Golden set provenance.** The 180 questions are AI-generated and human-reviewable
   but not exhaustively verified. Noise affects all variants equally, so it should not
   bias the comparison, but it bounds absolute hit rates.
5. **Single configuration.** One embedder, one reranker, one chunk size, one corpus,
   one enrichment model, one run.
6. **Page-level scoring.** A hit requires only the right (paper, page); it does not
   verify the retrieved chunk contains the target formula or table, nor measure answer
   quality.
7. **One model's vision, not vision in general.** A stronger multimodal model might
   separate from text extraction where this one does not.
8. **No comparison against parsing-free vision baselines** (ColPali, VisRAG). That is
   a different architecture, not a different arm of this ablation.

### If you want to push this further

Coverage is maxed at 100%, so question count is the only remaining lever on
statistical power. Roughly 3–4× more HARD_FORMULA questions would give the +0.087
effect a real chance of reaching significance. A second, stronger vision model would
test whether the vision-vs-text null is a property of the task or of this one model.

## Related work

Parsing-free vision RAG systems — VisRAG, ColPali, PixelRAG — sidestep text extraction
by embedding whole page images with a multimodal retriever, requiring a vision
embedding model and usually a training step, and returning pages rather than citable
spans. Structured-enrichment pipelines — RAG-Anything, NVIDIA's Nemotron scientific
pipeline, Anthropic's contextual retrieval — parse documents into typed elements and
store equations as LaTeX plus description as part of general ingestion, rather than as
a measured intervention. Formula OCR systems (Nougat, Mathpix) solve the extraction
step itself without addressing retrieval.

This work differs by being targeted (only pages that actually carry formula or table
questions), training-free (an off-the-shelf model over an ordinary text embedding
stack), stored as standalone citable documents keyed by source and page, and — the
actual contribution — **measured under a controlled ablation**.

Its most useful result is negative and methodological: holding model, page set, and
pipeline fixed, **the vision pathway showed no advantage over simply re-reading the
extracted text**, on two independent interventions. Work motivated by "extraction
destroys equations, so vision is required" should verify that premise on its own
corpus before paying for the vision pass.

## License

[MIT](LICENSE) for the code and analysis. Corpus PDFs belong to their respective
authors and are not redistributed here.
