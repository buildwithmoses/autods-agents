#!/usr/bin/env python3
"""Audit a page against the keyword it is meant to rank for.

    python scripts/onpage.py data/crawl.json --url <page> --keyword "target phrase"
    python scripts/onpage.py data/crawl.json --csv keywords.csv --out data/onpage.json

Two sources, deliberately: the crawl supplies the link graph (click depth, inbound
BODY links, the anchor text pointing at this page), and the page itself is fetched
live so the content checks run against what is served right now.

A page with no keyword is not audited. Scoring a page without knowing what it is
for produces confident nonsense, so the pairing is required input.
"""
from __future__ import annotations

import argparse
import csv as csvmod
import json
import re
import sys
from collections import deque
from pathlib import Path
from urllib.parse import urldefrag, urlparse

import requests
from bs4 import BeautifulSoup

UA = {"User-Agent": "Mozilla/5.0 (compatible; AutoDS-SEO/1.0; +https://www.autods.com)"}
GENERIC = {"read more", "learn more", "click here", "here", "more", "this", "link",
           "read", "see more", "find out more", "this page"}
WEIGHT = {"critical": 20, "warning": 7, "notice": 2}


def norm(u: str) -> str:
    u, _ = urldefrag(u or "")
    return u.rstrip("/") or u


def tokens(s: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", (s or "").lower())


def has_kw(text: str, kw: str) -> bool:
    """All keyword tokens present, in order, close together — catches 'best
    dropshipping tools' inside 'the best tools for dropshipping' without matching
    two words a paragraph apart."""
    t, k = tokens(text), tokens(kw)
    if not k or not t:
        return False
    joined = " ".join(t)
    if " ".join(k) in joined:
        return True
    idx, pos = [], 0
    for word in k:
        try:
            pos = t.index(word, pos) + 1
            idx.append(pos)
        except ValueError:
            return False
    return (idx[-1] - idx[0]) <= len(k) + 4


def click_depth(links: list[dict], start: str, target: str) -> int | None:
    graph: dict[str, set] = {}
    for l in links:
        if l["is_internal"]:
            graph.setdefault(norm(l["source_url"]), set()).add(norm(l["target_url"]))
    start, target = norm(start), norm(target)
    if start == target:
        return 0
    seen, q = {start}, deque([(start, 0)])
    while q:
        node, d = q.popleft()
        if d > 8:
            break
        for nxt in graph.get(node, ()):
            if nxt == target:
                return d + 1
            if nxt not in seen:
                seen.add(nxt)
                q.append((nxt, d + 1))
    return None


def audit(crawl: dict, url: str, keyword: str) -> dict:
    url_n = norm(url)
    links = crawl["links"]
    inbound = [l for l in links if l["is_internal"] and norm(l["target_url"]) == url_n]
    body_in = [l for l in inbound if l["placement"] == "body"]
    anchors = [l["anchor_text"].strip() for l in body_in if l["anchor_text"]]

    try:
        r = requests.get(url, headers=UA, timeout=25)
        status, html_text = r.status_code, r.text
    except Exception as e:  # noqa: BLE001
        return {"url": url, "keyword": keyword, "error": f"could not fetch: {type(e).__name__}"}

    soup = BeautifulSoup(html_text, "html.parser")
    for junk in soup(["script", "style", "noscript"]):
        junk.decompose()
    title = (soup.title.string or "").strip() if soup.title and soup.title.string else ""
    md = soup.find("meta", attrs={"name": re.compile("^description$", re.I)})
    meta = (md.get("content") or "").strip() if md else ""
    h1s = [h.get_text(" ", strip=True) for h in soup.find_all("h1")]
    h2s = [h.get_text(" ", strip=True) for h in soup.find_all("h2")]
    paras = [p.get_text(" ", strip=True) for p in soup.find_all("p")]
    first_para = next((p for p in paras if len(p.split()) > 15), "")
    text = soup.get_text(" ", strip=True)
    words = len(text.split())
    imgs = soup.find_all("img")
    missing_alt = sum(1 for i in imgs if not (i.get("alt") or "").strip())

    f: list[dict] = []
    add = lambda c, l, s: f.append({"code": c, "label": l, "severity": s})

    if status >= 400:
        add("status", f"Page returns {status}", "critical")

    # placement
    depth = click_depth(links, crawl["start_url"], url)
    if not body_in:
        add("orphan", "No inbound body links — navigation doesn't count", "critical")
    elif len(body_in) < 3:
        add("few_inbound", f"Only {len(body_in)} inbound body link(s)", "warning")
    if depth is None:
        add("unreachable", "Not reachable from the homepage by internal links", "warning")
    elif depth > 3:
        add("deep", f"{depth} clicks from the homepage", "warning")

    if anchors:
        generic = sum(1 for a in anchors if a.lower() in GENERIC)
        if generic and generic / len(anchors) >= 0.5:
            add("generic_anchors",
                f"{generic} of {len(anchors)} inbound anchors are generic", "warning")
        if not any(has_kw(a, keyword) for a in anchors):
            add("no_kw_anchor", "No inbound anchor contains the target keyword", "warning")

    # the page itself
    if not title:
        add("no_title", "Missing title tag", "critical")
    else:
        if not has_kw(title, keyword):
            add("kw_title", "Target keyword not in the title", "critical")
        if len(title) > 60:
            add("title_long", f"Title too long ({len(title)} chars)", "notice")
    if not meta:
        add("no_meta", "Missing meta description", "warning")
    elif not has_kw(meta, keyword):
        add("kw_meta", "Target keyword not in the meta description", "notice")
    if not h1s:
        add("no_h1", "Missing H1", "critical")
    else:
        if not has_kw(h1s[0], keyword):
            add("kw_h1", "Target keyword not in the H1", "warning")
        if len(h1s) > 1:
            add("multi_h1", f"Multiple H1s ({len(h1s)})", "notice")
    if first_para and not has_kw(first_para, keyword):
        add("kw_intro", "Target keyword not in the opening paragraph", "warning")
    if h2s and not any(has_kw(h, keyword) for h in h2s):
        add("kw_h2", "Target keyword in no H2", "notice")
    if words < 300:
        add("thin", f"Thin content ({words} words)", "warning")
    if imgs and missing_alt / len(imgs) >= 0.3:
        add("alt", f"{missing_alt} of {len(imgs)} images missing alt", "notice")

    score = max(0, 100 - sum(WEIGHT.get(x["severity"], 0) for x in f))

    rewrite = None
    if score < 85:
        kw = keyword.strip()
        rewrite = {
            "title": f"{kw.title()}: A Practical Guide"[:60],
            "meta": (f"{kw.title()} explained — what it is, how it works, and how to get "
                     f"started.")[:158],
            "h1": kw.title(),
            "note": "DRAFT for a human to edit. Never publish generated copy unreviewed.",
        }

    return {"url": url, "keyword": keyword, "status": status, "score": score,
            "click_depth": depth, "inbound_body_links": len(body_in),
            "inbound_total": len(inbound), "word_count": words,
            "title": title, "meta_description": meta, "h1": h1s[0] if h1s else "",
            "sample_anchors": anchors[:8], "findings": f, "rewrite": rewrite}


def main() -> None:
    ap = argparse.ArgumentParser(description="Audit pages against target keywords.")
    ap.add_argument("crawl_json")
    ap.add_argument("--url"); ap.add_argument("--keyword")
    ap.add_argument("--csv", help="CSV with url,keyword rows")
    ap.add_argument("--out", default="")
    a = ap.parse_args()

    crawl = json.loads(Path(a.crawl_json).read_text())
    pairs: list[tuple[str, str]] = []
    if a.csv:
        with open(a.csv, newline="", encoding="utf-8-sig") as fh:
            for row in csvmod.DictReader(fh):
                low = {k.lower().strip(): (v or "").strip() for k, v in row.items()}
                if low.get("url") and low.get("keyword"):
                    pairs.append((low["url"], low["keyword"]))
    elif a.url and a.keyword:
        pairs.append((a.url, a.keyword))
    else:
        ap.error("give --url and --keyword, or --csv with url,keyword columns")

    results = []
    for u, k in pairs:
        res = audit(crawl, u, k)
        results.append(res)
        if res.get("error"):
            print(f"  ERROR {u} — {res['error']}")
            continue
        crit = sum(1 for x in res["findings"] if x["severity"] == "critical")
        print(f"  {res['score']:>3}/100  {crit} critical  {u[:62]}  [{k}]")

    results.sort(key=lambda r: r.get("score", 0))
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps(results, indent=1))
        print(f"\n-> {a.out}")
    elif len(results) == 1 and not results[0].get("error"):
        r = results[0]
        print(f"\nscore {r['score']}/100 · depth {r['click_depth']} · "
              f"{r['inbound_body_links']} inbound body links · {r['word_count']} words")
        for x in r["findings"]:
            print(f"  [{x['severity'][:4]}] {x['label']}")
        if r["rewrite"]:
            print("\nDRAFT rewrite (for a human to edit):")
            for k2 in ("title", "meta", "h1"):
                print(f"  {k2:6s} {r['rewrite'][k2]}")


if __name__ == "__main__":
    main()
