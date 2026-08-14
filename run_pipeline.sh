#!/bin/zsh
#
# run_pipeline.sh — drive the study to completion, unattended and resumably.
#
# Designed to be run repeatedly on a schedule against a DAILY-quota API. Each run
# consumes whatever quota is available, saves progress, and exits. When enrichment
# is finally complete it rebuilds the stores, re-runs every variant, regenerates the
# analysis, and stops rescheduling itself.
#
# Safe to run at any time: every stage is idempotent and skips work already done.
#
#   ./run_pipeline.sh              # one pass
#   ./run_pipeline.sh --status     # report progress, change nothing
#
# Credentials: reads GROQ_API_KEY from the environment, or from ~/.groq_env if that
# file exists (chmod 600, kept OUTSIDE this repo so it is never committed).

set -u
cd "${0:A:h}" || exit 1

STAMP() { date "+%Y-%m-%d %H:%M:%S"; }
say()   { echo "[$(STAMP)] $*"; }

# The interpreter is pinned by ABSOLUTE PATH on purpose. cron runs without the
# conda activation that an interactive shell performs, so a bare `python3` there
# resolves to the system interpreter and every import fails. Override with
# STUDY_PYTHON=/path/to/python if this environment moves.
PYTHON="${STUDY_PYTHON:-/opt/anaconda3/envs/rag/bin/python3}"

if [[ ! -x "$PYTHON" ]]; then
  say "ERROR: interpreter not found at $PYTHON"
  say "set STUDY_PYTHON to the python that has this project's dependencies"
  exit 1
fi

DONE_MARKER=".pipeline_complete"
QUOTA_EXIT=75

[[ -f "$HOME/.groq_env" ]] && source "$HOME/.groq_env"

if [[ "${1:-}" == "--status" ]]; then
  "$PYTHON" audit_coverage.py
  [[ -f "$DONE_MARKER" ]] && say "PIPELINE COMPLETE (marker present)"
  exit 0
fi

if [[ -f "$DONE_MARKER" ]]; then
  say "pipeline already complete ($DONE_MARKER present) — nothing to do."
  say "delete $DONE_MARKER to force a re-run."
  exit 0
fi

if [[ -z "${GROQ_API_KEY:-}" ]]; then
  say "ERROR: GROQ_API_KEY not set and ~/.groq_env not found."
  exit 1
fi

# ---------------------------------------------------------------- enrichment ---
# Each stage: point pages_to_enrich.json at the right list, then enrich. A quota
# exit (75) stops this run entirely — later stages would hit the same wall.

enrich_stage() {
  local select_flag="$1" mode="$2" content="$3" label="$4"
  say "--- $label ---"
  "$PYTHON" pages_to_enrich.py "$select_flag" >/dev/null 2>&1
  local args=("$mode")
  [[ "$content" == "tables" ]] && args+=(--content tables)
  "$PYTHON" enrich.py "${args[@]}" 2>&1 | grep -v "deprecated"
  local rc=${pipestatus[1]}
  if [[ $rc -eq $QUOTA_EXIT ]]; then
    say "daily quota exhausted during '$label' — stopping. Will resume next run."
    "$PYTHON" pages_to_enrich.py --formula-questions-only >/dev/null 2>&1
    exit $QUOTA_EXIT
  fi
  return 0
}

# ------------------------------------------------------- one-time v1 reset ---
# The pilot run's enrichment files cover a DIFFERENT (132-page, unlogged) target
# list. Carrying them into this run would leave records for pages outside the new
# list, re-creating the mismatched-arms problem this run exists to fix. Archive
# them once, then start the enrichment arms clean.

if [[ ! -f enrichment_log_vision.json && -f enriched_vision.json ]]; then
  say "first run — archiving pilot v1 enrichment to pilot_v1/ and starting clean"
  mkdir -p pilot_v1
  for f in enriched_text.json enriched_vision.json pages_to_enrich.json \
           results_none.json results_text.json results_vision.json \
           results_none_perq.json results_text_perq.json results_vision_perq.json \
           final_results_table.txt significance_report.txt; do
    [[ -f "$f" ]] && cp "$f" "pilot_v1/$f"
  done
  rm -f enriched_text.json enriched_vision.json
  say "pilot v1 preserved in pilot_v1/ for comparison"
fi

say "===== enrichment pass starting ====="
enrich_stage --formula-questions-only vision formulas "vision formulas (54 pages)"
enrich_stage --formula-questions-only text   formulas "text formulas (same 54 pages)"
enrich_stage --tables-only            vision tables   "vision tables (31 pages)"
enrich_stage --tables-only            text   tables   "text tables (same 31 pages)"

# restore the formula list as the working default
"$PYTHON" pages_to_enrich.py --formula-questions-only >/dev/null 2>&1

# ------------------------------------------------------------- completeness ---
# Only proceed to the expensive rebuild when every arm has settled every page.

say "===== checking enrichment completeness ====="
"$PYTHON" - <<'PY'
import json, os, sys

def settled(log, targets):
    done = {(r["source"], r["page"]) for r in log if r["status"] in {"ok", "empty"}}
    return targets - done

def load(p):
    return json.load(open(p)) if os.path.exists(p) else []

qs = load("draft_questions.json")
formula_pages = {(q["paper"], q["page"]) for q in qs
                 if q["type"] in {"EASY_FORMULA", "HARD_FORMULA"}}
table_pages = {(q["paper"], q["page"]) for q in qs if q["type"] == "TABLE"}

pending = {}
for arm, targets in [("vision", formula_pages), ("text", formula_pages),
                     ("vision_tables", table_pages), ("text_tables", table_pages)]:
    missing = settled(load(f"enrichment_log_{arm}.json"), targets)
    if missing:
        pending[arm] = len(missing)

if pending:
    print("  incomplete: " + ", ".join(f"{k}={v} pages left" for k, v in pending.items()))
    sys.exit(1)
print("  all arms complete")
PY

if [[ $? -ne 0 ]]; then
  say "enrichment incomplete — will continue on the next scheduled run."
  exit $QUOTA_EXIT
fi

# ------------------------------------------------------------------ analysis ---
say "===== enrichment COMPLETE — rebuilding stores and re-running the study ====="

# Stores must be rebuilt: their contents changed. 'none' is unaffected by
# enrichment and is left alone.
for v in text vision vision_tables text_tables; do
  [[ -d "qdrant_$v" ]] && { say "removing stale store qdrant_$v"; rm -rf "qdrant_$v"; }
done

for v in none text vision vision_tables text_tables; do
  say "--- run_experiment.py $v ---"
  "$PYTHON" run_experiment.py "$v" 2>&1 | grep -viE "warning|deprecated"
done

say "--- make_results.py ---"
"$PYTHON" make_results.py 2>&1 | grep -v deprecated
say "--- analyze_significance.py ---"
"$PYTHON" analyze_significance.py 2>&1 | grep -v deprecated
say "--- audit_coverage.py ---"
"$PYTHON" audit_coverage.py 2>&1 | grep -v deprecated

touch "$DONE_MARKER"
say "===== PIPELINE COMPLETE ====="
say "results: final_results_table.txt, significance_report.txt"
say "the schedule will stop itself on the next run; remove it with: crontab -e"
