"""
audit_coverage.py — how much of the intended enrichment actually happened?

The published run enriched only ~23% of its target pages, and that went unnoticed
because nothing recorded which pages had been attempted. This script answers three
questions the headline table cannot:

  1. COVERAGE   — of the pages we meant to enrich, how many produced records, how
                  many were genuinely empty, and how many failed?
  2. MATCHING   — do the text and vision arms cover the SAME pages? If not, the two
                  are not a matched pair and text-vs-vision is confounded.
  3. TREATABLE  — how many golden questions target a page that was actually enriched?
                  Questions targeting unenriched pages cannot change between variants
                  and only dilute the measured effect.

Reads enrichment_log_*.json where present (written by the current enrich.py) and
falls back to inferring coverage from enriched_*.json for runs made before logging
existed — in that case 'empty' and 'failed' are indistinguishable, which is exactly
the ambiguity the log was added to remove.

Usage:
    python audit_coverage.py
"""

import json
import os
from collections import defaultdict

GOLDEN = "data/draft_questions.json"
PAGES_FILE = "data/pages_to_enrich.json"
ARMS = ["text", "vision", "text_tables", "vision_tables"]

# Each arm is only ever asked to enrich the pages in its own scope, so coverage must
# be measured against that scope. `pages_to_enrich.json` holds whichever selection ran
# last, so it cannot serve as the denominator for both experiments at once — the scope
# is derived from the golden set instead, which is fixed.
ARM_SCOPE_TYPES = {
    "text": {"EASY_FORMULA", "HARD_FORMULA"},
    "vision": {"EASY_FORMULA", "HARD_FORMULA"},
    "text_tables": {"TABLE"},
    "vision_tables": {"TABLE"},
}

# arms that should cover identical pages, and therefore be directly comparable
MATCHED_PAIRS = [("text", "vision"), ("text_tables", "vision_tables")]


def load(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path) as f:
        return json.load(f)


def arm_pages(arm):
    """(covered_pages, log_or_None) for one enrichment arm."""
    records = load(f"enrichment/enriched_{arm}.json", []) or []
    covered = {(r["source"], r["page"]) for r in records}
    log = load(f"enrichment/enrichment_log_{arm}.json")
    return covered, log, len(records)


def main():
    questions = load(GOLDEN, []) or []
    targets = {(p["paper"], p["page"]) for p in (load(PAGES_FILE, []) or [])}

    # which question types does each page serve?
    serves = defaultdict(set)
    for q in questions:
        serves[(q["paper"], q["page"])].add(q["type"])

    # the pages each experiment is responsible for, derived from the golden set
    scope = {arm: {p for p, types in serves.items() if types & wanted}
             for arm, wanted in ARM_SCOPE_TYPES.items()}

    print("=" * 78)
    print("  ENRICHMENT COVERAGE AUDIT")
    print("=" * 78)
    print(f"  pages serving >=1 formula question : {len(scope['text'])}")
    print(f"  pages serving >=1 table question   : {len(scope['text_tables'])}")
    print(f"  pages in {PAGES_FILE} (last selection run): {len(targets)}")

    present = []
    for arm in ARMS:
        covered, log, n_rec = arm_pages(arm)
        if not covered and not log:
            continue
        present.append((arm, covered))
        tgt = scope[arm]
        print()
        print(f"  --- arm: {arm} ---")
        print(f"    {n_rec} records over {len(covered)} pages", end="")
        if tgt:
            print(f"  ({len(covered & tgt)}/{len(tgt)} = "
                  f"{len(covered & tgt)/len(tgt):.0%} of in-scope pages)")
        else:
            print()
        if log:
            counts = defaultdict(int)
            for r in log:
                counts[r["status"]] += 1
            never = len(tgt) - len(log) if tgt else 0
            print(f"    log: " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items()))
                  + (f", never_attempted={never}" if never > 0 else ""))
            errs = [r for r in log if r["status"] in {"error", "skipped"}]
            for r in errs[:5]:
                print(f"      ! {r['source']} p{r['page']}: {r['error'][:90]}")
            if len(errs) > 5:
                print(f"      ... and {len(errs) - 5} more")
        else:
            print(f"    NO LOG — cannot distinguish 'no content on page' from")
            print(f"    'the call failed'. Re-run with the current enrich.py to")
            print(f"    populate enrichment_log_{arm}.json.")

    # --- matching within each experiment: the two arms must cover identical pages ---
    cov = dict(present)
    for a, b in MATCHED_PAIRS:
        if a not in cov or b not in cov:
            continue
        t, v = cov[a], cov[b]
        union = t | v
        j = len(t & v) / len(union) if union else 0.0
        print()
        print(f"  --- arm matching ({a} vs {b}) ---")
        print(f"    both arms: {len(t & v)}   {a}-only: {len(t - v)}   "
              f"{b}-only: {len(v - t)}   Jaccard: {j:.2f}")
        if j < 0.9:
            print(f"    WARNING: the arms do not cover the same pages, so {a} is not a")
            print(f"    matched control and {a}-vs-{b} comparisons are confounded.")

    # --- treatable questions ---
    if questions and present:
        print()
        print("  --- treatable questions (target page actually enriched) ---")
        for arm, covered in present:
            hit = [q for q in questions if (q["paper"], q["page"]) in covered]
            by_type = defaultdict(int)
            for q in hit:
                by_type[q["type"]] += 1
            print(f"    {arm:<14} {len(hit):>4}/{len(questions)} "
                  f"({len(hit)/len(questions):>3.0%})   "
                  + "  ".join(f"{k}={by_type.get(k, 0)}" for k in
                              ["EASY_FORMULA", "HARD_FORMULA", "TABLE", "PROSE"]))
        print()
        print("    Questions outside these sets cannot change between variants; they")
        print("    dilute the measured effect without contributing evidence.")
    print("=" * 78)


if __name__ == "__main__":
    main()
