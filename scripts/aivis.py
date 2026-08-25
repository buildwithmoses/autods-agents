#!/usr/bin/env python3
"""Measure how the AI engines answer for a brand.

    export DATAFORSEO_USERNAME=... DATAFORSEO_PASSWORD=...
    python scripts/aivis.py prompts.csv --brand "AutoDS" \
        --competitors dsers,spocket,zendrop --out data/aivis.json

prompts.csv needs a `prompt` column — buyer questions ("best dropshipping
software"), not keywords.

Every engine is reached through DataForSEO on your own account, so this bills you
per prompt per sample. It prints the cost it actually spent, taken from the API's
own task["cost"], not an estimate.

Brand matching is a plain word-boundary regex on purpose: no model in the
measurement path, so the same answer always scores the same way and any number
here can be audited by hand.
"""
from __future__ import annotations

import argparse
import csv as csvmod
import json
import os
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import requests

DFS = "https://api.dataforseo.com"
LLM_ENGINES = ("chat_gpt", "claude", "gemini", "perplexity")
AIO = "google_ai_overview"

# Cheapest web-search-capable model per engine. A flagship answer and a cheap-tier
# answer are not the same surface — a client on ChatGPT Plus sees the former — but
# flagships cost up to 300x more per answer. Override with --models if fidelity
# matters more than spend on a given run.
CHEAP_MODEL = {"chat_gpt": "gpt-4o-mini", "claude": "claude-haiku-4-5",
               "gemini": "gemini-2.5-flash-lite", "perplexity": "sonar"}


def creds() -> tuple[str, str]:
    u, p = os.environ.get("DATAFORSEO_USERNAME"), os.environ.get("DATAFORSEO_PASSWORD")
    if not (u and p):
        sys.exit("Set DATAFORSEO_USERNAME and DATAFORSEO_PASSWORD (see CONNECTIONS.md).")
    return u, p


def call(path: str, payload: dict, auth, retries: int = 2):
    """One task. Returns (result, cost) — DataForSEO prices every task and returns
    it, and dropping that is how a scan ends up looking free."""
    last = None
    for i in range(retries + 1):
        if i:
            time.sleep(3.0 * i)
        try:
            r = requests.post(f"{DFS}{path}", auth=auth, json=[payload], timeout=180)
            r.raise_for_status()
            task = (r.json().get("tasks") or [{}])[0]
            if task.get("status_code") != 20000:
                raise RuntimeError(task.get("status_message"))
            return task.get("result") or [], float(task.get("cost") or 0)
        except Exception as e:  # noqa: BLE001
            last = e
    raise RuntimeError(f"{path}: {last}")


def balance(auth) -> float | None:
    try:
        res, _ = call("/v3/appendix/user_data", {}, auth)
        return float(((res[0] or {}).get("money") or {}).get("balance") or 0)
    except Exception:  # noqa: BLE001
        return None


def flatten(result: dict) -> tuple[str, list]:
    """DataForSEO nests the answer as result.items[].sections[]."""
    text, anns = "", []
    for item in (result.get("items") or []):
        for sec in (item.get("sections") or []):
            if sec.get("type") == "text":
                text += sec.get("text") or ""
                anns.extend(sec.get("annotations") or [])
    return text, anns


def rx(terms: list[str]):
    clean = [re.escape(t.strip()) for t in terms if t and t.strip()]
    if not clean:
        return None
    return re.compile(r"(?<![\w-])(" + "|".join(clean) + r")(?![\w-])", re.I)


def walk_aio(item, texts, refs):
    if isinstance(item, dict):
        if item.get("text"):
            texts.append(item["text"])
        for r in (item.get("references") or []):
            if r.get("url"):
                refs.append(r["url"])
        for v in item.values():
            walk_aio(v, texts, refs)
    elif isinstance(item, list):
        for v in item:
            walk_aio(v, texts, refs)


def main() -> None:
    ap = argparse.ArgumentParser(description="Measure AI-engine visibility for a brand.")
    ap.add_argument("prompts_csv")
    ap.add_argument("--brand", required=True, help="brand name as it appears in prose")
    ap.add_argument("--brand-terms", default="", help="extra spellings, comma separated")
    ap.add_argument("--competitors", default="", help="comma separated names")
    ap.add_argument("--domain", default="", help="your domain, for citation matching")
    ap.add_argument("--engines", default=",".join(LLM_ENGINES + (AIO,)))
    ap.add_argument("--samples", type=int, default=1)
    ap.add_argument("--limit", type=int, default=0, help="first N prompts (test runs)")
    ap.add_argument("--out", default="data/aivis.json")
    ap.add_argument("--yes", action="store_true", help="skip the cost confirmation")
    a = ap.parse_args()

    auth = creds()
    with open(a.prompts_csv, newline="", encoding="utf-8-sig") as fh:
        prompts = [r["prompt"].strip() for r in csvmod.DictReader(fh)
                   if (r.get("prompt") or "").strip()]
    if a.limit:
        prompts = prompts[:a.limit]
    if not prompts:
        sys.exit("No prompts found — the CSV needs a 'prompt' column.")

    engines = [e.strip() for e in a.engines.split(",") if e.strip()]
    calls = len(prompts) * a.samples * len(engines)
    bal = balance(auth)
    print(f"{len(prompts)} prompts x {a.samples} sample(s) x {len(engines)} engines "
          f"= {calls} paid calls")
    print(f"rough cost ~${calls * 0.011:.2f} (mixed cheap tier) · balance "
          f"{'$%.2f' % bal if bal is not None else 'unknown'}")
    if not a.yes:
        if input("continue? [y/N] ").strip().lower() not in ("y", "yes"):
            sys.exit("cancelled")

    brand_rx = rx([a.brand] + [t for t in a.brand_terms.split(",") if t.strip()])
    comps = [c.strip() for c in a.competitors.split(",") if c.strip()]
    comp_rx = {c: rx([c]) for c in comps}
    dom = a.domain.replace("https://", "").replace("http://", "").replace("www.", "").strip("/")

    rows, spend, errors = [], 0.0, []
    for engine in engines:
        for p in prompts:
            for n in range(1, a.samples + 1):
                try:
                    if engine == AIO:
                        res, cost = call("/v3/serp/google/organic/live/advanced", {
                            "keyword": p, "location_name": "United States",
                            "language_code": "en", "load_async_ai_overview": True,
                            "depth": 20}, auth)
                        texts, refs = [], []
                        for r in res:
                            for item in (r.get("items") or []):
                                if (item or {}).get("type") == "ai_overview":
                                    walk_aio(item, texts, refs)
                        text, cites = " ".join(dict.fromkeys(texts)), refs
                        model = None
                    else:
                        payload = {"user_prompt": p, "web_search": True,
                                   "model_name": CHEAP_MODEL.get(engine)}
                        res, cost = call(
                            f"/v3/ai_optimization/{engine}/llm_responses/live", payload, auth)
                        text, anns = "", []
                        model = None
                        for r in res:
                            t, an = flatten(r)
                            text += t
                            anns.extend(an)
                            model = r.get("model_name") or model
                        cites = [x.get("url") for x in anns if isinstance(x, dict) and x.get("url")]
                except Exception as e:  # noqa: BLE001 — one bad sample is not a failed run
                    errors.append(f"{engine}/{p[:40]}: {e}")
                    continue

                spend += cost
                mentioned = bool(brand_rx and text and brand_rx.search(text))
                cited = bool(dom and any(dom in (c or "") for c in cites))
                rows.append({
                    "engine": engine, "model": model, "prompt": p, "sample": n,
                    "brand_mentioned": mentioned, "own_cited": cited,
                    "competitors_mentioned": sorted(
                        c for c, r_ in comp_rx.items() if r_ and text and r_.search(text)),
                    "citations": cites[:20], "cost": cost,
                    "answer_chars": len(text),
                })
            print(f"  {engine:20s} {sum(1 for r in rows if r['engine']==engine):>4}/"
                  f"{len(prompts)*a.samples} · ${spend:.4f}", end="\r", flush=True)
        print()

    n = len(rows) or 1
    pct = lambda x: round(100 * x / n, 1)
    tally: Counter = Counter()
    for r in rows:
        for c in r["competitors_mentioned"]:
            tally[c] += 1
    own = sum(1 for r in rows if r["brand_mentioned"])
    per_engine = defaultdict(lambda: {"n": 0, "m": 0, "c": 0})
    for r in rows:
        e = per_engine[r["engine"]]
        e["n"] += 1
        e["m"] += r["brand_mentioned"]
        e["c"] += r["own_cited"]

    gaps = sorted({r["prompt"] for r in rows
                   if not r["brand_mentioned"] and r["competitors_mentioned"]})

    out = {
        "brand": a.brand, "answers": len(rows), "spend_usd": round(spend, 6),
        "mention_rate": pct(own),
        "citation_rate": pct(sum(1 for r in rows if r["own_cited"])),
        "share_of_voice": round(100 * own / max(1, own + sum(tally.values())), 1),
        "by_engine": {k: {"answers": v["n"],
                          "mention_rate": round(100 * v["m"] / max(1, v["n"]), 1),
                          "citation_rate": round(100 * v["c"] / max(1, v["n"]), 1)}
                      for k, v in per_engine.items()},
        "competitors": [{"name": c, "mentions": v} for c, v in tally.most_common()],
        "mention_gap": gaps, "errors": errors, "rows": rows,
    }
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=1))

    print(f"\n{a.brand}: named in {own} of {len(rows)} answers ({out['mention_rate']}%)")
    print(f"citation rate {out['citation_rate']}% · share of voice {out['share_of_voice']}%")
    for e, v in out["by_engine"].items():
        print(f"  {e:20s} mention {v['mention_rate']:>5}%  cited {v['citation_rate']:>5}%")
    if out["competitors"]:
        print("  rivals: " + ", ".join(f"{c['name']} {c['mentions']}"
                                       for c in out["competitors"][:6]))
    print(f"\nmention gap: {len(gaps)} prompts where rivals appear and you don't")
    print(f"spent ${spend:.4f} · {len(errors)} errors -> {a.out}")


if __name__ == "__main__":
    main()
