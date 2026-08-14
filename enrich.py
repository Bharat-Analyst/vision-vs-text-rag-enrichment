"""
enrich.py — generate TEXT and VISION formula enrichments for the golden-set pages.

Produces two files the experiment compares:
    enriched_text.json     — formulas explained from the garbled EXTRACTED TEXT
    enriched_vision.json   — formulas explained from the PAGE IMAGE (the method)

Both output the same record shape (so ingestion.load_formula_documents reads either):
    {"source": "<pdf>", "page": <int>, "latex": "<...>", "explanation": "<...>"}

Only enriches pages listed in pages_to_enrich.json (run pages_to_enrich.py first).
Both modes are RESUMABLE — re-running skips pages already attempted successfully.

Every attempt is recorded in enrichment_log_<mode>[_tables].json with a status:
    ok      — call succeeded, N records extracted
    empty   — call succeeded, page genuinely has nothing to extract
    error   — call failed (exception text kept)
    skipped — source PDF not found
Without this log, a page that crashed is indistinguishable from a page that has no
formulas, and coverage cannot be audited. Resumability keys off the log, so 'empty'
pages are not retried while 'error' pages are.

Usage:
    python enrich.py text                        # formulas from extracted text
    python enrich.py vision                      # formulas from page images (the method)
    python enrich.py vision --content tables     # tables instead of formulas
    python enrich.py vision --limit 3            # test on 3 pages first
    python enrich.py vision --retry-errors       # re-attempt only previously failed pages
"""

import os
import sys
import json
import time
import base64
import re

import urllib.request
import urllib.error

import fitz  # pymupdf
from groq import Groq
from groq import RateLimitError, BadRequestError


# ---- config ----
CORPUS_DIR = "corpus"
PAGES_FILE = "data/pages_to_enrich.json"
# Vision provider. Groq's free tier caps at 200k tokens/DAY, which is ~1.5 days of
# quota for this study's 85 pages; Gemini's free tier is limited per-minute instead,
# so the same work finishes in under an hour. Both were checked against the same page
# and produced identical LaTeX, so this is a throughput choice, not a quality one.
VISION_PROVIDER = os.environ.get("VISION_PROVIDER", "gemini")   # "gemini" | "groq"
TEXT_PROVIDER = os.environ.get("TEXT_PROVIDER", "gemini")       # "gemini" | "groq"

# BOTH arms default to the SAME model on purpose. The study asks whether reading a
# formula off the page IMAGE beats reading it off the garbled extracted TEXT. If the
# two arms used different models, a win for vision could just mean "the vision arm's
# model is better", which is not the question. Holding the model fixed leaves input
# modality as the only difference between them.
GEMINI_MODEL = "gemini-3.6-flash"
GROQ_VISION_MODEL = "qwen/qwen3.6-27b"
GROQ_TEXT_MODEL = "llama-3.3-70b-versatile"
# OpenRouter. The ':free' suffix means $0 per call; account credit only raises the
# request-rate tier (~50/day at zero balance, ~1000/day once credited), so a small
# top-up buys throughput rather than usage.
OPENROUTER_MODEL = os.environ.get("OPENROUTER_MODEL", "google/gemini-2.5-flash")
PAGE_DELAY = int(os.environ.get("PAGE_DELAY", "1"))
DPI = 150
RATE_LIMIT_WAIT = 30        # seconds; multiplied by attempt number
RATE_LIMIT_RETRIES = 6      # per page, before giving up and logging an error

# Exit code meaning "out of daily quota, nothing more can be done right now".
# The scheduled driver treats this as 'come back later', not as a failure.
EXIT_QUOTA_EXHAUSTED = 75   # EX_TEMPFAIL


def redact(text):
    """Strip credentials before anything is written to disk.

    Gemini passes the API key as a URL query parameter, and a urllib error can carry
    the full URL in its message. That text goes straight into enrichment_log_*.json,
    which is committed — so redact on the way in rather than hoping errors stay clean.
    """
    s = str(text)
    s = re.sub(r"key=[A-Za-z0-9_\-]{10,}", "key=<redacted>", s)
    s = re.sub(r"AIzaSy[A-Za-z0-9_\-]{10,}", "<redacted-gemini-key>", s)
    s = re.sub(r"gsk_[A-Za-z0-9]{10,}", "<redacted-groq-key>", s)
    s = re.sub(r"sk-or-v1-[A-Za-z0-9]{10,}", "<redacted-openrouter-key>", s)
    s = re.sub(r"sk-proj-[A-Za-z0-9_\-]{10,}", "<redacted-openai-key>", s)
    s = re.sub(r"Bearer\s+[A-Za-z0-9._\-]{10,}", "Bearer <redacted>", s)
    return s


def is_daily_quota_error(exc):
    """True for a per-DAY token cap, as opposed to a per-minute burst limit.

    A per-minute limit clears in seconds and is worth waiting out. A daily cap
    (Groq's TPD) will not clear for hours, so grinding through retries just burns
    wall-clock time and leaves the run looking hung.
    """
    msg = str(exc).lower()
    return "per day" in msg or "tpd" in msg or "tokens per day" in msg

_client = None


def get_client():
    """Groq client, created on first use — reads GROQ_API_KEY from the environment.

    Constructed lazily so that `python enrich.py` with no arguments prints usage
    instead of dying on a missing key, and so importing this module for its prompts
    or helpers does not require credentials.
    """
    global _client
    if _client is None:
        if not os.environ.get("GROQ_API_KEY"):
            raise SystemExit(
                "GROQ_API_KEY is not set.\n"
                '  export GROQ_API_KEY="gsk_..."   # never hardcode it in this file'
            )
        _client = Groq()
    return _client


def load_pages_to_enrich():
    with open(PAGES_FILE) as f:
        return json.load(f)


def pdf_path(paper):
    base = os.path.basename(paper)
    direct = os.path.join(CORPUS_DIR, base)
    if os.path.exists(direct):
        return direct
    stem = base.replace(".pdf", "")
    for f in os.listdir(CORPUS_DIR):
        if f.startswith(stem) and f.endswith(".pdf"):
            return os.path.join(CORPUS_DIR, f)
    return None


def load_existing(outfile):
    if os.path.exists(outfile):
        with open(outfile) as f:
            return json.load(f)
    return []


def save(records, outfile):
    with open(outfile, "w") as f:
        json.dump(records, f, indent=2)


# ---- attempt log: the difference between "no formulas" and "the call failed" ----

def load_log(logfile):
    """{(source, page): status_record} for every page attempted so far."""
    return {(r["source"], r["page"]): r for r in load_existing(logfile)}


def save_log(log, logfile):
    ordered = sorted(log.values(), key=lambda r: (r["source"], r["page"]))
    with open(logfile, "w") as f:
        json.dump(ordered, f, indent=2)


def needs_attempt(log, paper, page, retry_errors_only=False):
    """Should this page be (re-)attempted?

    'ok' and 'empty' are settled — the call succeeded and we know the answer.
    'error' and 'skipped' are retried, since those are usually transient (rate
    limits, truncated responses) rather than facts about the page.
    """
    rec = log.get((paper, page))
    if rec is None:
        return not retry_errors_only
    return rec["status"] in {"error", "skipped"}


def extract_json(text):
    """Pull JSON out of a model response, handling think-blocks and markdown fences."""
    if not text:
        return None
    # strip reasoning-model <think> blocks
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    # strip markdown code fences
    text = text.replace("```json", "").replace("```", "")
    # find a JSON array
    m = re.search(r"\[.*\]", text, re.DOTALL)
    if m:
        try:
            return json.loads(m.group())
        except json.JSONDecodeError:
            pass
    # fallback: single object
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if m:
        try:
            obj = json.loads(m.group())
            return [obj] if isinstance(obj, dict) else obj
        except json.JSONDecodeError:
            pass
    return None


# ---- TEXT enrichment ----

def get_page_text(path, page_num):
    doc = fitz.open(path)
    idx = page_num - 1
    idx = max(0, min(idx, len(doc) - 1))
    text = doc[idx].get_text()
    doc.close()
    return text


FORMULA_TEXT_PROMPT = """This is text extracted from a scientific paper page. The
extraction may have garbled mathematical formulas. Identify any FORMULAS/equations on
this page and, for each, give the LaTeX and a plain-language explanation.

EXTRACTED TEXT:
{raw}

Respond with ONLY a JSON array (empty [] if no formulas):
[{{"latex": "<LaTeX of the formula>", "explanation": "<what it computes, in plain words>"}}]"""

TABLE_TEXT_PROMPT = """This is text extracted from a scientific paper page. The
extraction may have scrambled the row/column structure of any TABLES. Identify any
tables on this page and, for each, reconstruct it as markdown and describe what it
reports.

EXTRACTED TEXT:
{raw}

Respond with ONLY a JSON array (empty [] if no tables):
[{{"latex": "<the table as markdown>", "explanation": "<caption + what the table reports and its headline numbers, in plain words>"}}]"""


def enrich_text_page(paper, page, content="formulas"):
    path = pdf_path(paper)
    if not path:
        raise FileNotFoundError(f"no PDF for {paper}")
    raw = get_page_text(path, page)[:4000]
    template = TABLE_TEXT_PROMPT if content == "tables" else FORMULA_TEXT_PROMPT

    filled = template.format(raw=raw)
    if TEXT_PROVIDER == "gemini":
        out = _gemini(filled)
    elif TEXT_PROVIDER == "openrouter":
        out = _openrouter(filled)
    else:
        resp = get_client().chat.completions.create(
            model=GROQ_TEXT_MODEL,
            messages=[{"role": "user", "content": filled}],
            temperature=0,
        )
        out = resp.choices[0].message.content
    parsed = extract_json(out) or []
    return [{"source": paper, "page": page, "content_type": content,
             "latex": item.get("latex", ""), "explanation": item.get("explanation", "")}
            for item in parsed if isinstance(item, dict)]


# ---- VISION enrichment ----

def render_page_png_b64(path, page_num):
    doc = fitz.open(path)
    idx = page_num - 1
    idx = max(0, min(idx, len(doc) - 1))
    pix = doc[idx].get_pixmap(dpi=DPI)
    png = pix.tobytes("png")
    doc.close()
    return base64.b64encode(png).decode()


FORMULA_VISION_PROMPT = """Look at this scientific paper page. Identify every mathematical
FORMULA/equation shown. For each, transcribe the exact LaTeX and give a plain-language
explanation of what it computes.

Respond with ONLY a JSON array (empty [] if no formulas):
[{"latex": "<exact LaTeX>", "explanation": "<what it computes, in plain words>"}]"""

TABLE_VISION_PROMPT = """Look at this scientific paper page. Identify every TABLE shown.
For each, transcribe it as markdown preserving the row and column structure, and give a
plain-language description of what it reports, including its caption and headline numbers.

Respond with ONLY a JSON array (empty [] if no tables):
[{"latex": "<the table as markdown>", "explanation": "<caption + what the table reports, in plain words>"}]"""


class QuotaError(Exception):
    """Provider refused the call for quota reasons — surfaced like RateLimitError."""


def _gemini(prompt, b64=None):
    """Call Gemini through the REST API (no extra SDK dependency).

    With b64 the page image is attached (vision arm); without it the prompt already
    contains the extracted text (text arm). Same model either way — that identity is
    what makes the two arms comparable.
    """
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise SystemExit(
            "GEMINI_API_KEY is not set.\n"
            '  export GEMINI_API_KEY="..."   # or set VISION_PROVIDER=groq'
        )
    parts = [{"text": prompt}]
    if b64:
        parts.append({"inline_data": {"mime_type": "image/png", "data": b64}})
    body = json.dumps({
        "contents": [{"parts": parts}],
        "generationConfig": {"temperature": 0},
    }).encode()
    url = (f"https://generativelanguage.googleapis.com/v1beta/models/"
           f"{GEMINI_MODEL}:generateContent?key={key}")
    req = urllib.request.Request(url, data=body,
                                 headers={"Content-Type": "application/json"})
    try:
        resp = json.load(urllib.request.urlopen(req, timeout=180))
    except urllib.error.HTTPError as e:
        detail = e.read().decode()[:300]
        # 429 here is a per-minute cap, which a short backoff clears.
        if e.code == 429:
            raise QuotaError(f"gemini 429: {detail}")
        raise RuntimeError(f"gemini HTTP {e.code}: {detail}")

    cand = (resp.get("candidates") or [{}])[0]
    parts = (cand.get("content") or {}).get("parts") or []
    return "".join(p.get("text", "") for p in parts)


def _openrouter(prompt, b64=None):
    """Call OpenRouter. Same function serves both arms — image attached or not."""
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        raise SystemExit(
            "OPENROUTER_API_KEY is not set.\n"
            '  export OPENROUTER_API_KEY="sk-or-v1-..."'
        )
    content = [{"type": "text", "text": prompt}]
    if b64:
        content.append({"type": "image_url",
                        "image_url": {"url": f"data:image/png;base64,{b64}"}})
    body = json.dumps({
        "model": OPENROUTER_MODEL,
        "temperature": 0,
        "messages": [{"role": "user", "content": content}],
    }).encode()
    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/chat/completions", data=body,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                 "X-Title": "rag-formula-enrichment"})
    try:
        resp = json.load(urllib.request.urlopen(req, timeout=180))
    except urllib.error.HTTPError as e:
        detail = e.read().decode()[:300]
        if e.code in (429, 402):
            raise QuotaError(f"openrouter {e.code}: {detail}")
        raise RuntimeError(f"openrouter HTTP {e.code}: {detail}")
    if resp.get("error"):
        raise QuotaError(f"openrouter: {str(resp['error'])[:300]}")
    return resp["choices"][0]["message"].get("content") or ""


def _groq_vision(b64, prompt):
    resp = get_client().chat.completions.create(
        model=GROQ_VISION_MODEL,
        messages=[{
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url",
                 "image_url": {"url": f"data:image/png;base64,{b64}"}},
            ],
        }],
        temperature=0,
        reasoning_effort="none"
    )
    return resp.choices[0].message.content


def enrich_vision_page(paper, page, content="formulas"):
    path = pdf_path(paper)
    if not path:
        raise FileNotFoundError(f"no PDF for {paper}")
    b64 = render_page_png_b64(path, page)
    prompt = TABLE_VISION_PROMPT if content == "tables" else FORMULA_VISION_PROMPT

    if VISION_PROVIDER == "gemini":
        raw = _gemini(prompt, b64)
    elif VISION_PROVIDER == "openrouter":
        raw = _openrouter(prompt, b64)
    else:
        raw = _groq_vision(b64, prompt)
    parsed = extract_json(raw) or []
    return [{"source": paper, "page": page, "content_type": content,
             "latex": item.get("latex", ""), "explanation": item.get("explanation", "")}
            for item in parsed if isinstance(item, dict)]


# ---- driver ----

def main():
    if len(sys.argv) < 2 or sys.argv[1] not in {"text", "vision"}:
        print("usage: python enrich.py [text|vision] "
              "[--content formulas|tables] [--limit N] [--retry-errors]")
        sys.exit(1)
    mode = sys.argv[1]

    content = "formulas"
    if "--content" in sys.argv:
        content = sys.argv[sys.argv.index("--content") + 1]
        if content not in {"formulas", "tables"}:
            print("--content must be 'formulas' or 'tables'")
            sys.exit(1)

    limit = None
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])
    retry_errors_only = "--retry-errors" in sys.argv

    suffix = "" if content == "formulas" else "_tables"
    outfile = f"enrichment/enriched_{mode}{suffix}.json"
    logfile = f"enrichment/enrichment_log_{mode}{suffix}.json"

    records = load_existing(outfile)
    log = load_log(logfile)
    pages = load_pages_to_enrich()

    todo = [p for p in pages
            if needs_attempt(log, p["paper"], p["page"], retry_errors_only)]
    if limit:
        todo = todo[:limit]

    settled = sum(1 for r in log.values() if r["status"] in {"ok", "empty"})
    print(f"{mode}/{content}: {len(pages)} target pages, {settled} settled "
          f"({sum(1 for r in log.values() if r['status'] == 'ok')} with records), "
          f"{len(todo)} to attempt now\n")

    enrich_fn = enrich_text_page if mode == "text" else enrich_vision_page

    def record_status(paper, page, status, n=0, error=""):
        log[(paper, page)] = {"source": paper, "page": page, "status": status,
                              "n_records": n, "error": redact(error)[:300]}
        save_log(log, logfile)

    for i, p in enumerate(todo, 1):
        paper, page = p["paper"], p["page"]
        # Drop any stale records for this page before re-attempting, so a retry
        # cannot silently duplicate what a previous partial run already wrote.
        records = [r for r in records
                   if not (r["source"] == paper and r["page"] == page)]
        # A rate limit says nothing about the page, so retry THIS page with backoff
        # rather than moving on. Advancing would leave the page unattempted and
        # unlogged — invisible to both a retry pass and a coverage audit, which is
        # how the first study lost most of its coverage without anyone noticing.
        for attempt in range(1, RATE_LIMIT_RETRIES + 1):
            try:
                found = enrich_fn(paper, page, content)
                records.extend(found)
                save(records, outfile)
                record_status(paper, page, "ok" if found else "empty", len(found))
                print(f"  [{i}/{len(todo)}] {paper} p{page}: {len(found)} {content}"
                      + ("" if found else "  (none found)"))
                time.sleep(PAGE_DELAY)
                break
            except (RateLimitError, QuotaError) as e:
                # A DAILY token cap will not clear within any sane backoff, so stop
                # the whole run and let the scheduler retry later. The page is left
                # unlogged on purpose: it was never examined, so it must stay in the
                # queue rather than be recorded as a failure.
                if is_daily_quota_error(e):
                    print(f"\n  DAILY TOKEN QUOTA EXHAUSTED — stopping cleanly.")
                    print(f"  {str(e)[:200]}")
                    print(f"  progress saved; re-run to resume where this left off.")
                    save_log(log, logfile)
                    sys.exit(EXIT_QUOTA_EXHAUSTED)
                if attempt == RATE_LIMIT_RETRIES:
                    record_status(paper, page, "error", 0, f"rate limited x{attempt}: {e}")
                    print(f"  giving up on {paper} p{page} after {attempt} rate limits")
                    break
                wait = RATE_LIMIT_WAIT * attempt        # linear backoff
                print(f"  rate limit on {paper} p{page} — waiting {wait}s "
                      f"(attempt {attempt}/{RATE_LIMIT_RETRIES})")
                time.sleep(wait)
            except FileNotFoundError as e:
                record_status(paper, page, "skipped", 0, e)
                print(f"  skip {paper} p{page}: {e}")
                break
            except BadRequestError as e:
                record_status(paper, page, "error", 0, e)
                print(f"  bad request {paper} p{page}: {e}")
                break
            except Exception as e:
                record_status(paper, page, "error", 0, e)
                print(f"  error {paper} p{page}: {e}")
                break

    n_ok = sum(1 for r in log.values() if r["status"] == "ok")
    n_empty = sum(1 for r in log.values() if r["status"] == "empty")
    n_err = sum(1 for r in log.values() if r["status"] in {"error", "skipped"})
    print(f"\ndone. {len(records)} {content} records in {outfile}")
    print(f"log -> {logfile}: {n_ok} ok, {n_empty} empty, {n_err} error/skipped, "
          f"{len(pages) - len(log)} never attempted")
    if n_err:
        print(f"  re-attempt just the failures with: "
              f"python enrich.py {mode} --content {content} --retry-errors")


if __name__ == "__main__":
    main()