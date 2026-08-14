"""
analyze_significance.py — are the enrichment effects distinguishable from noise?

The headline table reports hit rates, but a hit-rate difference over 180 questions
says nothing on its own about whether the difference would survive a different sample
of questions. This script answers that, using the per-question outcomes written by
run_experiment.py (results/results_<variant>_perq.json).

Two tests, both appropriate for PAIRED binary outcomes — every variant answers the
identical question set, so the arms are not independent samples and an unpaired
proportion test would be the wrong tool:

  1. Exact McNemar — considers only the DISCORDANT questions (one variant hit, the
     other missed). Questions both variants get right, or both get wrong, carry no
     information about which is better. Under the null "the two variants are equally
     likely to win a discordant pair", the wins are Binomial(n=b+c, p=0.5).

  2. Bootstrap CI — resample questions with replacement, recompute the hit-rate
     difference each time, and report the 95% percentile interval. An interval that
     straddles zero means the sign of the effect is not established.

Covers both experiments: formula enrichment (text/vision) and table enrichment
(text_tables/vision_tables), which share the `none` baseline and golden set.

Usage:
    python analyze_significance.py            # writes results/significance_report.txt
"""

import json
import os
import random
from collections import defaultdict

from scipy.stats import binomtest

VARIANTS = ["none", "text", "vision", "text_tables", "vision_tables"]
TYPES = ["EASY_FORMULA", "HARD_FORMULA", "TABLE", "PROSE", "ALL"]

# (arm_a, arm_b, experiment label). Every comparison is paired over the same 180 questions.
COMPARISONS = [
    ("none", "vision", "formula enrichment"),
    ("none", "text", "formula enrichment"),
    ("text", "vision", "formula enrichment"),
    ("none", "vision_tables", "table enrichment"),
    ("none", "text_tables", "table enrichment"),
    ("text_tables", "vision_tables", "table enrichment"),
]

# which enrichment file backs each arm, and which question types that arm targets.
ARM_SCOPE = {
    "text": ("enrichment/enriched_text.json", {"EASY_FORMULA", "HARD_FORMULA"}),
    "vision": ("enrichment/enriched_vision.json", {"EASY_FORMULA", "HARD_FORMULA"}),
    "text_tables": ("enrichment/enriched_text_tables.json", {"TABLE"}),
    "vision_tables": ("enrichment/enriched_vision_tables.json", {"TABLE"}),
}

N_BOOT = 10000
SEED = 0


def load_perq(variant):
    path = f"results/results_{variant}_perq.json"
    if not os.path.exists(path):
        return None
    with open(path) as f:
        return json.load(f)


def check_alignment(data, present):
    """All variants must have scored the same questions in the same order."""
    ref_key = present[0]
    ref = [(r["idx"], r["type"]) for r in data[ref_key]]
    for v in present[1:]:
        got = [(r["idx"], r["type"]) for r in data[v]]
        if got != ref:
            raise SystemExit(
                f"question sets differ between '{ref_key}' and '{v}' — the runs are "
                f"not paired and cannot be compared this way. Re-run every variant "
                f"against the same draft_questions.json."
            )
    return len(ref)


def mcnemar(hits_a, hits_b):
    """Exact McNemar. b = a-only wins, c = b-only wins. Returns (b, c, p)."""
    b = sum(1 for x, y in zip(hits_a, hits_b) if x and not y)
    c = sum(1 for x, y in zip(hits_a, hits_b) if y and not x)
    if b + c == 0:
        return b, c, 1.0
    return b, c, binomtest(c, b + c, 0.5).pvalue


def bootstrap_ci(hits_a, hits_b, n_boot=N_BOOT, seed=SEED):
    """95% percentile CI for hit_rate(b) - hit_rate(a), resampling questions."""
    rng = random.Random(seed)
    n = len(hits_a)
    if n == 0:
        return 0.0, 0.0
    diffs = []
    idx_range = range(n)
    for _ in range(n_boot):
        idx = [rng.randrange(n) for _ in idx_range]
        da = sum(hits_a[i] for i in idx) / n
        db = sum(hits_b[i] for i in idx) / n
        diffs.append(db - da)
    diffs.sort()
    lo = diffs[int(0.025 * n_boot)]
    hi = diffs[int(0.975 * n_boot) - 1]
    return lo, hi


def enriched_pages(arm):
    """(source, page) pairs that actually received enrichment records."""
    path = ARM_SCOPE[arm][0]
    if not os.path.exists(path):
        return set()
    with open(path) as f:
        return {(r["source"], r["page"]) for r in json.load(f)}


def restricted_analysis(data, present, lines):
    """Effect measured only on questions whose target page was actually enriched.

    An arm only enriches the pages in its own scope — formula arms touch the 54 pages
    carrying formula questions, table arms the 31 carrying table questions. Questions
    pointing anywhere else cannot change between variants by construction, and
    including them in the denominator dilutes the effect toward zero.

    The restriction is defined purely by TREATMENT COVERAGE — which pages got enriched
    — and never by outcome, so it is not outcome-selective. It does not change
    McNemar's p (the discordant pairs are identical either way); it changes only the
    effect-size denominator.
    """
    with open("data/draft_questions.json") as f:
        questions = json.load(f)

    lines.append("")
    lines.append("=" * 78)
    lines.append("  RESTRICTED ANALYSIS — questions whose target page was actually enriched")
    lines.append("=" * 78)

    for arm in ["vision", "text", "vision_tables", "text_tables"]:
        if arm not in present:
            continue
        pages = enriched_pages(arm)
        if not pages:
            continue
        scope_types = ARM_SCOPE[arm][1]
        # pages this arm was ASKED to cover = distinct target pages of in-scope questions
        targeted = {(q["paper"], q["page"]) for q in questions
                    if q["type"] in scope_types}
        keep = [i for i, q in enumerate(questions) if (q["paper"], q["page"]) in pages]
        if not keep:
            continue
        base = [int(data["none"][i]["hit"]) for i in keep]
        armh = [int(data[arm][i]["hit"]) for i in keep]
        n = len(keep)
        rb, ra = sum(base) / n, sum(armh) / n
        b, c, p = mcnemar(base, armh)
        full_delta = (sum(int(r["hit"]) for r in data[arm])
                      - sum(int(r["hit"]) for r in data["none"])) / len(questions)
        cov = len(pages & targeted) / len(targeted) if targeted else 0.0
        lines.append("")
        lines.append(f"  none vs {arm}, restricted to the {n} questions targeting an "
                     f"enriched page")
        lines.append(f"    ({len(pages & targeted)} of {len(targeted)} in-scope pages "
                     f"enriched = {cov:.0%} coverage)")
        lines.append(f"    hit_none = {rb:.3f}   hit_{arm} = {ra:.3f}   "
                     f"Δ = {ra - rb:+.3f}   (b={b}, c={c}, p={p:.4f})")
        lines.append(f"    full-set Δ was {full_delta:+.3f} — the same {c - b} net "
                     f"flips spread over all {len(questions)} questions")


def main():
    loaded = {v: load_perq(v) for v in VARIANTS}
    present = [v for v in VARIANTS if loaded[v]]
    missing = [v for v in VARIANTS if not loaded[v]]
    if "none" not in present:
        raise SystemExit("missing results/results_none_perq.json — "
                         "run: python run_experiment.py none")
    data = {v: loaded[v] for v in present}
    n_total = check_alignment(data, present)

    # hits[variant][type] -> list of 0/1, aligned across variants
    hits = {v: defaultdict(list) for v in present}
    for v in present:
        for r in data[v]:
            hits[v][r["type"]].append(int(r["hit"]))
            hits[v]["ALL"].append(int(r["hit"]))

    lines = []
    bar = "=" * 78
    lines.append(bar)
    lines.append("  SIGNIFICANCE ANALYSIS — paired tests over the golden set")
    lines.append(f"  {n_total} questions, {N_BOOT} bootstrap resamples, seed={SEED}")
    lines.append(bar)
    if missing:
        lines.append(f"  (skipped, no results file: {', '.join(missing)})")

    all_b = []          # every b across every comparison, for the CI caveat below
    n_discordant = []
    current_exp = None

    for a, b_arm, exp in COMPARISONS:
        if a not in present or b_arm not in present:
            continue
        if exp != current_exp:
            lines.append("")
            lines.append(f"  ### EXPERIMENT: {exp.upper()}")
            current_exp = exp
        lines.append("")
        lines.append(f"  {a.upper()} vs {b_arm.upper()}")
        lines.append("  " + "-" * 74)
        lines.append(
            f"  {'TYPE':<14}{'n':>5}{'  hit_' + a:>16}{'  hit_' + b_arm:>16}"
            f"{'Δ':>9}{'b':>4}{'c':>4}{'p':>9}   95% CI"
        )
        for t in TYPES:
            ha, hb = hits[a][t], hits[b_arm][t]
            n = len(ha)
            if n == 0:
                continue
            ra, rb = sum(ha) / n, sum(hb) / n
            bb, cc, p = mcnemar(ha, hb)
            lo, hi = bootstrap_ci(ha, hb)
            sig = "*" if p < 0.05 else " "
            if t == "ALL":
                all_b.append(bb)
                n_discordant.append(bb + cc)
            lines.append(
                f"  {t:<14}{n:>5}{ra:>16.3f}{rb:>16.3f}{rb - ra:>+9.3f}"
                f"{bb:>4}{cc:>4}{p:>9.4f}{sig}  [{lo:+.3f}, {hi:+.3f}]"
            )

    lines.append("")
    lines.append(bar)
    lines.append("  LEGEND")
    lines.append(bar)
    lines.append("    b   = questions the FIRST variant hit and the second missed")
    lines.append("    c   = questions the SECOND variant hit and the first missed")
    lines.append("    p   = exact McNemar two-sided p-value over the b+c discordant pairs")
    lines.append("    *   = p < 0.05")
    lines.append("    CI  = 95% bootstrap percentile interval on the hit-rate difference;")
    lines.append("          an interval containing 0.000 means the sign is not established")
    lines.append("")
    lines.append("    Questions both variants hit, or both miss, are uninformative about")
    lines.append("    which is better — only b and c carry evidence. That is why p can be")
    lines.append("    large even when the hit-rate difference looks sizeable.")
    lines.append("")
    lines.append("  WARNING — do not read the bootstrap CI as a second significance test.")
    lines.append("    The CI and McNemar answer different questions, and on discordant")
    lines.append("    counts this small the CI is the less trustworthy of the two.")
    if all_b and max(all_b) == 0:
        worst = min(n for n in n_discordant if n) if any(n_discordant) else 0
        lines.append("")
        lines.append(f"    In particular, b=0 in every overall comparison here: no variant")
        lines.append(f"    ever lost a question another won. The per-question difference is")
        lines.append(f"    then >= 0 for EVERY question, so a resample can only produce a")
        lines.append(f"    difference of 0 by excluding ALL discordant questions — with as")
        lines.append(f"    few as {worst} discordant out of {n_total} that happens in about")
        lines.append(f"    {(1 - worst / n_total) ** n_total:.1%} of resamples, under 2.5%, so the lower bound")
        lines.append(f"    sits above zero automatically. That is an artifact of a one-sided,")
        lines.append(f"    low-count statistic, NOT independent evidence.")
    else:
        lines.append("")
        lines.append("    Quote McNemar. The CI is reported for effect size only.")

    restricted_analysis(data, present, lines)

    lines.append("")
    lines.append(bar)

    report = "\n".join(lines)
    print(report)
    os.makedirs("results", exist_ok=True)
    with open("results/significance_report.txt", "w") as f:
        f.write(report + "\n")
    print("\nsaved -> results/significance_report.txt")


if __name__ == "__main__":
    main()
