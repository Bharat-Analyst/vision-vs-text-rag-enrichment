# Plan: from underpowered pilot to a publishable result

Current status: vision enrichment shows +0.028 hit rate overall (+0.085 on treatable
questions), exact McNemar **p = 0.0625** — directionally positive, not significant.
The binding constraint is the number of questions that *can* change, and that is
governed by enrichment coverage, not by golden-set size.

Nothing below requires writing new questions.

---

## Diagnosis: where the coverage actually went

`pages_to_enrich.py` was run with **no selection flag**, taking all 132 pages
referenced by any question — prose included — of which only 30 produced vision
records. (The `--formulas-only` step written into the original README was never what
actually ran; it would have selected 85.) That "23% coverage" figure is therefore
misleading, and the breakdown matters for deciding what to fix:

| Page group | Count | Vision-enriched | Interpretation |
|---|---|---|---|
| Serves ≥1 formula question | 54 | 19 (35%) | **the real gap** |
| Serves only TABLE questions | 28 | 4 | `[]` is *correct* — prompt asks for formulas only |
| Serves TABLE and/or PROSE, no formula question | 50 | 7 | over-selected; low value for formula enrichment |

Two distinct problems, previously conflated:

1. **Selection was far too broad.** Running with no flag took every referenced page,
   including prose-only pages that contain no formulas at all — 78 of the 132 have no
   formula question attached. Vision spend went to pages that could not move a formula
   metric, and an empty result on those is correct behaviour, not failure.
2. **Genuine failure on formula pages.** 35 of 54 formula-bearing pages produced no
   records. Whether those are extraction failures, rate-limit casualties, or pages
   that truly have no transcribable formula is **currently unknowable** — failures
   were never recorded. Task 1 fixes that.

---

## Task 1 — Make coverage auditable  ✅ IMPLEMENTED

**Problem.** `enrich.py` caught every exception, logged it to stdout, and moved on.
A page that errored, hit a rate limit, or returned `[]` left no artifact. Resumability
keyed off "does this page have ≥1 record", so a page that legitimately has no formulas
was retried on every single re-run, while a page that crashed looked identical to one
that succeeded with nothing to report.

**Fix.** Every attempted page now writes a status record to
`enrichment_log_<mode>.json`: `ok` (n records), `empty` (call succeeded, no formulas),
`error` (with the exception text), or `skipped` (PDF not found). Resumability keys off
this log, so `empty` pages are not retried and `error` pages are — which is the
behaviour you want on a rate-limited API.

**Payoff.** You can answer "what is my actual coverage, and why" with
`python audit_coverage.py` instead of guessing.

---

## Task 2 — Narrow the target list  ✅ IMPLEMENTED

**Fix.** `pages_to_enrich.py` gained `--formula-questions-only`, selecting only pages
that serve an EASY_FORMULA or HARD_FORMULA question (**54** pages, down from 132), and
`--tables-only` for the table arm (**31** pages, see Task 4). Verified counts:
no flag = 132, `--formulas-only` = 85, `--formula-questions-only` = 54,
`--tables-only` = 31.

**Payoff.** Concentrates vision spend on the 54 pages where formula enrichment can
actually move a formula metric — 2.4× less API traffic for strictly more relevant
coverage.

---

## Task 3 — Complete the enrichment  ⏳ SCHEDULED, RUNNING AUTOMATICALLY

**This is the task that determines whether the result becomes significant.**

### The real constraint: Groq's daily token cap

Attempting this on 2026-08-13 surfaced a limit that governs the whole schedule:

```
429: Rate limit reached for model `qwen/qwen3.6-27b` ... service tier `on_demand`
     on tokens per day (TPD): Limit 200000, Used 199190
```

The cap is **per day, per model** — not a per-minute throttle that a short backoff
can ride out. Measured cost is ~2,400 prompt tokens per page at 150 DPI, ~3,500
including output, so:

| Arm | Pages | Tokens |
|---|---|---|
| vision formulas | 54 | ~189,000 |
| vision tables | 31 | ~108,500 |
| **total vision** | 85 | **~297,500** vs 200,000/day |

Roughly **1.5 days of free-tier quota**. The text arms use a different model
(`llama-3.3-70b-versatile`) with its own separate quota, so they are not affected.

Anyone reproducing this on Groq's free tier will hit the same wall. Budget two days,
or use a paid tier.

### Automation

`run_pipeline.sh` drives everything unattended and resumably, installed as an hourly
cron job:

```
17 * * * * /bin/zsh -lc 'cd "<repo>" && ./run_pipeline.sh >> pipeline.log 2>&1'
```

Each run consumes whatever quota has refilled, saves progress, and exits `75` on a
daily cap. When all four arms are complete it rebuilds the stores, runs all five
variants, regenerates the analysis, writes `.pipeline_complete`, and every later run
becomes a no-op. Watch it with `./run_pipeline.sh --status` or `tail -f pipeline.log`.

Two supporting fixes this exposed, both now in `enrich.py`:

- **Rate limits no longer skip pages silently.** The original handler slept 60s and
  advanced to the next page *without logging*, so a throttled run marched through the
  whole list recording nothing — the likely cause of the pilot's missing coverage,
  and indistinguishable from a hang while it happened.
- **Daily caps exit cleanly** (`is_daily_quota_error`) instead of burning retries on a
  limit that will not clear for hours.

### Manual invocation

```bash
export GROQ_API_KEY="gsk_..."          # rotated key — the old one was exposed
python pages_to_enrich.py --formula-questions-only
python enrich.py vision                 # resumable; re-run until audit shows no errors
python enrich.py text                   # same page set -> matched arms (Task 5)
python audit_coverage.py                # confirm coverage before re-running the study
python run_experiment.py none && python run_experiment.py text && python run_experiment.py vision
python make_results.py && python analyze_significance.py
```

Delete `qdrant_text/` and `qdrant_vision/` first so the stores rebuild with the new
records. `qdrant_none/` is unaffected and can stay.

**Projected payoff**, holding the observed flip rate among treatable questions
constant (10.6%):

| Coverage of formula pages | Treatable questions | Net flips | Projected p |
|---|---|---|---|
| 35% (today) | 47 | 5 | 0.0625 |
| 60% | ~80 | ~9 | ~0.02 |
| 90% | ~120 | ~13 | ~0.005 |

**This projection is an argument for where to spend effort, not a promise.** It
assumes the 35 unenriched formula pages behave like the 19 that worked. They may be
systematically harder — if the vision model failed on them, difficulty is the likely
reason, and difficult pages may also be ones where enrichment helps less. Task 1's
logging will tell you which, before you spend the API budget.

---

## Task 4 — Enrich tables  ⏳ SCHEDULED (code ✅ ready)

TABLE is currently a passive control: 35 questions, 0.400 hit rate, unchanged across
all three arms. Enriching tables converts it into a **second independent test of the
same hypothesis** — higher scientific value per unit of effort than anything else
available, because it reuses the existing question set entirely.

**Code is implemented**: `enrich.py --content tables` uses a table-specific prompt
(markdown transcription + caption + description) and writes
`enriched_<mode>_tables.json`. `run_experiment.py` gained a `vision_tables` variant.

```bash
python pages_to_enrich.py --tables-only     # 31 pages serving TABLE questions
python enrich.py vision --content tables
rm -rf qdrant_vision_tables
python run_experiment.py vision_tables
python analyze_significance.py
```

If tables move and prose stays flat, the mechanism claim gets much stronger. If
tables *don't* move while formulas do, that is also a genuine and reportable finding
about where vision enrichment applies.

---

## Task 5 — Match the two arms  ⚙️ FALLS OUT OF TASK 3

Text and vision currently overlap on 14 pages (Jaccard 0.29), so `text` is not a
matched control and the mechanism claim — "text enrichment fails because it re-reads
the same garbled extraction" — is unproven. Running both arms over the same
`pages_to_enrich.json` in Task 3 makes them matched by construction. Verify with
`python audit_coverage.py`, which reports the Jaccard overlap between arms.

---

## Task 6 — Report the restricted analysis  ✅ IMPLEMENTED

`analyze_significance.py` reports exact McNemar, bootstrap CIs, and a
coverage-restricted effect size, and the README leads with the significance verdict
rather than the raw percentages. The restriction is defined by treatment coverage,
never by outcome, and this is stated explicitly so it cannot read as cherry-picking.

The README also warns against reading the bootstrap CI as a second significance test:
with `b = 0` everywhere, the interval excludes zero as an artifact of a one-sided
low-count statistic, not as corroboration.

---

## Publish checklist

Publishable **now**, framed as a pilot — Tasks 1, 2, 6 are done and the README is
honest about the rest.

Before pushing:

- [ ] **Rotate the Groq key.** A `gsk_…` key was hardcoded in `enrich.py` and is
      compromised. Removed from the file; revoke it at console.groq.com.
- [x] ~~Confirm `VISION_MODEL`~~ — verified live on the account and returning clean
      LaTeX; the stale `# UPDATE...` comment is removed.
- [ ] **After the pipeline completes**, update the README's results tables, abstract,
      and significance section with the v2 numbers. The pilot run is preserved in
      `pilot_v1/` for comparison. The README currently documents v1.
- [ ] Add a LICENSE file.
- [ ] Skim `corpus.md` titles (extracted programmatically).

After Tasks 3–5, re-run the full pipeline and update the README tables. If the result
becomes significant, retitle from "statistically inconclusive" to the actual finding.
If it does not, that is a publishable negative result about targeted vision
enrichment — say so plainly rather than burying it.
