# TODO — vision enrichment study

Everything left between here and a published repo. Status as of 2026-08-14.

Strategy and rationale live in [`PLAN.md`](PLAN.md); this is the checklist.

---

## Study status: COMPLETE

All four enrichment arms finished at **100% coverage, zero failures**, and all five
variants have been scored, analysed, and written up.

- [x] **vision formulas** — 54/54 pages, 332 records
- [x] **text formulas** — 54/54 pages, 358 records
- [x] **vision tables** — 31/31 pages, 45 records
- [x] **text tables** — 31/31 pages, 44 records
- [x] Arms matched: Jaccard **1.00** in both experiments (`python audit_coverage.py`)
- [x] Five variants scored; `results/final_results_table.txt` covers both experiments
- [x] `results/significance_report.txt` covers all six paired comparisons

### Headline

Table enrichment is **significant** (TABLE 0.400 → 0.600, McNemar p = 0.016).
Formula enrichment is directional but not significant (HARD_FORMULA 0.674 → 0.761,
p = 0.125). **Vision never beat text** — identical hit rates on the targeted type in
both experiments, p = 1.000 overall in both. That null, replicated across two
independent interventions, is the study's firmest result.

---

## Before pushing

- [ ] **Rotate the Groq key.** ⚠️ The key was pasted in a chat transcript and was once
      hardcoded in `enrich.py` and in `Test_Files/Test_fetching.py`. Both files are now
      clean, but the key itself is compromised regardless of what the repo contains.
      Revoke at console.groq.com, then update `~/.groq_env` (mode 600, outside the
      repo) or the pipeline loses auth.
- [x] **Add a LICENSE.** MIT, code only; corpus PDFs belong to their authors.
- [ ] **Skim `corpus.md`.** All 30 titles were extracted programmatically from PDF
      first pages; four ambiguous ones were hand-checked, the rest were not.
- [ ] **Create the GitHub repo and add a remote.** Currently **0 commits, no
      remote** — `git init` has run, nothing else.
- [x] `.gitignore` excludes `corpus/*.pdf`, all `qdrant_*/`, `pipeline.log`,
      `.pipeline_complete`, `.claude/`, and `.env`.
- [ ] Sanity-check the committed payload is ~1 MB, not ~160 MB.

### Known rough edges (cosmetic, not blocking)

- `run_pipeline.sh` still assumes Groq (`GROQ_API_KEY`, `~/.groq_env`) while the
  reported results were produced through OpenRouter. The per-step commands in the
  README are the accurate path; the driver needs its provider handling generalised.
- `enrich.py` provider defaults (`VISION_PROVIDER=gemini`, `GEMINI_MODEL`) do not name
  the model the published results used. Set `VISION_PROVIDER`/`TEXT_PROVIDER`
  explicitly when reproducing.
- `enrichment_log_*.json` records status but not the model used — so the logs cannot
  by themselves prove both arms ran on the same model. Worth adding.

---

## Optional, if the formula result stays underpowered

- [ ] **Grow the golden set.** Coverage is now maxed at 100%, so question count is
      the only remaining lever on statistical power. ~3–4× more HARD_FORMULA
      questions would give the +0.087 effect a real chance of reaching p < 0.05.
- [ ] **Report MRR alongside hit rate** in the significance analysis. MRR uses rank
      information that binary hit/miss discards, so it may detect movement that
      McNemar cannot.
- [ ] **Second vision model** for a robustness check, quota permitting.
- [x] **Publish the negative result plainly.** Done — "vision showed no advantage
      over re-reading the extracted text, and here is the controlled ablation showing
      it" now leads the README rather than being buried.

---

## Done

- [x] Remove the hardcoded Groq API key from `enrich.py`; lazy client reads env.
- [x] `.gitignore`, `requirements.txt` (pinned), `corpus.md` (30 papers + fetch script).
- [x] Honest README with real McNemar numbers, not just percentages.
- [x] Per-question outcome logging — paired significance tests were impossible without it.
- [x] `analyze_significance.py` — exact McNemar, bootstrap CIs, coverage-restricted effect.
- [x] `audit_coverage.py` — coverage, arm matching, treatable-question counts.
- [x] Enrichment attempt logging (`ok`/`empty`/`error`/`skipped`) — the pilot could not
      distinguish "no formulas here" from "the call failed".
- [x] Fixed rate-limit handling: retries the same page instead of silently skipping it.
      The old behaviour is the likely cause of the pilot's 35 missing formula pages.
- [x] Daily-quota detection — exits cleanly instead of grinding for hours.
- [x] Narrowed page selection (`--formula-questions-only` 54, `--tables-only` 31).
- [x] Table enrichment prompts + `text_tables`/`vision_tables` variants.
- [x] `run_pipeline.sh` — resumable, self-terminating, interpreter pinned for cron.
- [x] Verified the published pilot reproduces byte-for-byte before changing anything.
