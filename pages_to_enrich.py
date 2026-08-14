"""
pages_to_enrich.py — figure out which pages the golden set actually tests.

We only need to enrich pages our golden questions reference (not the whole corpus).
This writes pages_to_enrich.json listing the (paper, page) pairs to enrich.

Selection modes, narrowest first:

    --formula-questions-only   pages serving an EASY_FORMULA or HARD_FORMULA question.
                               The right target for FORMULA enrichment: a page that
                               only serves TABLE questions cannot move a formula
                               metric, so spending vision calls on it is waste.
    --tables-only              pages serving a TABLE question. The target for the
                               table arm (enrich.py --content tables).
    --formulas-only            EASY_FORMULA + HARD_FORMULA + TABLE pages. Kept for
                               backwards compatibility — this is what the published
                               run used, and it over-selects: 132 pages of which 78
                               serve no formula question at all.
    (no flag)                  every referenced page, PROSE included.
"""

import sys
import json

GOLDEN = "data/draft_questions.json"

MODES = {
    "--formula-questions-only": {"EASY_FORMULA", "HARD_FORMULA"},
    "--tables-only": {"TABLE"},
    "--formulas-only": {"EASY_FORMULA", "HARD_FORMULA", "TABLE"},
}


def main():
    with open(GOLDEN) as f:
        questions = json.load(f)

    chosen = [f for f in MODES if f in sys.argv]
    if len(chosen) > 1:
        print(f"pick one selection mode, got: {' '.join(chosen)}")
        sys.exit(1)
    keep_types = MODES[chosen[0]] if chosen else None
    label = chosen[0] if chosen else "(all types)"

    pages = set()
    for q in questions:
        if keep_types and q["type"] not in keep_types:
            continue
        pages.add((q["paper"], q["page"]))

    page_list = [{"paper": p, "page": pg} for p, pg in sorted(pages)]
    with open("data/pages_to_enrich.json", "w") as f:
        json.dump(page_list, f, indent=2)

    print(f"{len(questions)} questions")
    print(f"{len(pages)} unique pages to enrich  {label}")
    print(f"saved -> pages_to_enrich.json")

    # breakdown by type
    by_type = {}
    for q in questions:
        by_type.setdefault(q["type"], set()).add((q["paper"], q["page"]))
    print("\nunique pages by type:")
    for t, pgs in sorted(by_type.items()):
        print(f"  {t:14s}: {len(pgs)}")


if __name__ == "__main__":
    main()