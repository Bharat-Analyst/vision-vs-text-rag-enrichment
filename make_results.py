"""
make_results.py — combine the variants into the final comparison tables.

Reads results/results_<variant>.json (produced by run_experiment.py) and prints/saves
the study's main result: Hit Rate and MRR for each question type across variants.

Two independent experiments share the same `none` baseline and the same golden set,
so they are reported as two blocks rather than one five-column table:

  FORMULA ENRICHMENT   none | text | vision           (54 formula-bearing pages)
  TABLE ENRICHMENT     none | text_tables | vision_tables   (31 table-bearing pages)

Mixing them into one row would invite reading `vision` against `vision_tables`, which
is meaningless — they enrich disjoint page content and each targets a different
question type.
"""

import json
import os

FORMULA_ARMS = ["none", "text", "vision"]
TABLE_ARMS = ["none", "text_tables", "vision_tables"]
TYPES = ["EASY_FORMULA", "HARD_FORMULA", "TABLE", "PROSE", "ALL"]


def load(variant):
    path = f"results/results_{variant}.json"
    if not os.path.exists(path):
        print(f"  (missing {path} — run: python run_experiment.py {variant})")
        return None
    with open(path) as f:
        return json.load(f)


def block(lines, title, arms, data, metric, target_type):
    """One hit-rate or MRR table for a set of arms."""
    have = [v for v in arms if data.get(v)]
    if not have:
        return
    bar = "=" * 74
    lines.append(bar)
    lines.append(f"  {title} — {metric.upper()} by question type")
    lines.append(bar)
    lines.append(f"  {'TYPE':<14}" + "".join(f"{v:>14}" for v in have))
    lines.append("  " + "-" * (14 + 14 * len(have)))
    for t in TYPES:
        row = f"  {t:<14}"
        for v in have:
            val = data[v].get(t, {}).get(metric)
            row += f"{val:>14.3f}" if val is not None else f"{'—':>14}"
        # mark the row the intervention actually targets
        if t == target_type:
            row += "   <- targeted"
        lines.append(row)
    lines.append("")


def main():
    variants = FORMULA_ARMS + [v for v in TABLE_ARMS if v not in FORMULA_ARMS]
    data = {v: load(v) for v in variants}
    if not any(data.values()):
        print("No results files found. Run run_experiment.py for each variant first.")
        return

    lines = []
    bar = "=" * 74

    lines.append(bar)
    lines.append("  FINAL RESULTS — 180 golden questions, identical set for every arm")
    lines.append(bar)
    lines.append("")

    block(lines, "EXPERIMENT 1: FORMULA ENRICHMENT", FORMULA_ARMS, data,
          "hit_rate", "HARD_FORMULA")
    block(lines, "EXPERIMENT 1: FORMULA ENRICHMENT", FORMULA_ARMS, data,
          "mrr", "HARD_FORMULA")
    block(lines, "EXPERIMENT 2: TABLE ENRICHMENT", TABLE_ARMS, data,
          "hit_rate", "TABLE")
    block(lines, "EXPERIMENT 2: TABLE ENRICHMENT", TABLE_ARMS, data,
          "mrr", "TABLE")

    lines.append(bar)
    lines.append("  READING THE RESULT")
    lines.append(bar)

    def delta(t, arm):
        if not (data.get("none") and data.get(arm)):
            return None
        a = data["none"].get(t, {}).get("hit_rate")
        b = data[arm].get(t, {}).get("hit_rate")
        return None if a is None or b is None else (a, b, b - a)

    for label, t, arm in [
        ("formula enrichment on HARD_FORMULA (text)", "HARD_FORMULA", "text"),
        ("formula enrichment on HARD_FORMULA (vision)", "HARD_FORMULA", "vision"),
        ("table enrichment on TABLE (text)", "TABLE", "text_tables"),
        ("table enrichment on TABLE (vision)", "TABLE", "vision_tables"),
    ]:
        d = delta(t, arm)
        if d:
            lines.append(f"    {label:<44} {d[0]:.3f} -> {d[1]:.3f}  (Δ {d[2]:+.3f})")

    lines.append("")
    lines.append("    PROSE is the untouched control in both experiments — it should")
    lines.append("    not move. Each experiment's non-targeted types are controls too:")
    lines.append("    formula enrichment must not move TABLE, and vice versa.")
    lines.append("")
    lines.append("    Hit rates are NOT evidence of significance on their own.")
    lines.append("    See significance_report.txt (python analyze_significance.py).")
    lines.append(bar)

    report = "\n".join(lines)
    print(report)
    os.makedirs("results", exist_ok=True)
    with open("results/final_results_table.txt", "w") as f:
        f.write(report + "\n")
    print("\nsaved -> results/final_results_table.txt")


if __name__ == "__main__":
    main()
