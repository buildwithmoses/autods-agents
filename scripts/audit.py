#!/usr/bin/env python3
"""Turn a crawl into a ranked findings list.

    python scripts/audit.py data/crawl.json --out data/findings.json

Two things this does that a naive detector pass does not:

1. It re-resolves every suspect link target with redirects DISABLED, so a dead
   link and a link that merely redirects stop sharing a bucket. A 404 is an
   issue; a 301 to a live page is a warning; a target we could not reach is
   NEITHER — reporting our own throttling as the site's broken link is how you
   hand someone a false positive with their name on it.
2. It refuses to report orphans from a truncated crawl, where "no inbound links"
   usually means "we stopped crawling before we found them".
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import time
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests

UA = {"User-Agent": "Mozilla/5.0 (compatible; AutoDS-SEO/1.0; +https://www.autods.com)"}
MAX_HOPS = 6
TRANSIENT = {408, 429, 500, 502, 503, 504, 522, 524}
ASSET_EXT = (".js", ".css", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".ico",
             ".woff", ".woff2", ".ttf", ".pdf", ".mp4", ".zip", ".xml")
SYSTEM_SUBSTR = ("/cdn-cgi/", "email-protect", "/wp-json/", "/wp-admin/",
                 "/wp-includes/", "/xmlrpc.php")

# Page types that legitimately lack body copy or an H1 — never flag them for it.
EXEMPT_PATTERNS = ("/login", "/signin", "/signup", "/register", "/checkout", "/cart",
                   "/account", "/dashboard", "/lp/", "/page/", "/author/", "/tag/",
                   "/category/")


def path_of(u: str) -> str:
    return (urlparse(u).path or "/").lower()


def is_exempt(u: str) -> bool:
    p = path_of(u)
    return any(x in p for x in EXEMPT_PATTERNS)


def folder_of(u: str) -> str:
    parts = [x for x in (urlparse(u).path or "").split("/") if x]
    return f"/{parts[0]}" if parts else "/"


# ────────────────────────────────────────────────────────── link resolution ──

def fetch_status(url: str, attempts: int = 3):
    last = None
    for i in range(attempts):
        try:
            r = requests.head(url, headers=UA, allow_redirects=False, timeout=15)
            # Many origins mishandle HEAD. Re-check with GET before believing any
            # failure verdict, including a 3xx that arrives without a Location.
            if (r.status_code in (403, 405, 501)
                    or (r.status_code >= 400 and "Location" not in r.headers)
                    or (300 <= r.status_code < 400 and "Location" not in r.headers)):
                r = requests.get(url, headers=UA, allow_redirects=False,
                                 timeout=25, stream=True)
                r.close()
            if r.status_code in TRANSIENT and i < attempts - 1:
                time.sleep(2.0 * (i + 1))
                continue
            return r
        except Exception as e:  # noqa: BLE001
            last = e
            if i < attempts - 1:
                time.sleep(1.5 * (i + 1))
    fetch_status.last_error = type(last).__name__ if last else "Unreachable"
    return None


def resolve(url: str) -> dict:
    chain, cur = [], url
    for _ in range(MAX_HOPS):
        r = fetch_status(cur)
        if r is None:
            chain.append([cur, 0])
            return {"chain": chain, "final_status": 0, "final_url": cur,
                    "note": getattr(fetch_status, "last_error", "Unreachable")}
        sc, loc = r.status_code, r.headers.get("Location")
        chain.append([cur, sc])
        if 300 <= sc < 400 and loc:
            nxt = urljoin(cur, loc)
            if any(nxt == h[0] for h in chain):
                return {"chain": chain, "final_status": sc, "final_url": nxt, "note": "loop"}
            cur = nxt
            continue
        return {"chain": chain, "final_status": sc, "final_url": cur, "note": None}
    return {"chain": chain, "final_status": chain[-1][1] if chain else 0,
            "final_url": cur, "note": "too_many_hops"}


def verdict(res: dict) -> tuple[str, str]:
    sc = res.get("final_status") or 0
    note = res.get("note")
    hops = max(0, len(res.get("chain") or []) - 1)
    if note == "loop":
        return "broken", "Redirect loop — never resolves"
    if note == "too_many_hops":
        return "redirect", f"Still redirecting after {MAX_HOPS} hops — trace by hand"
    if sc == 0:
        return "unknown", f"Could not verify ({note}) — re-check before acting"
    if sc in (401, 403):
        return "blocked", f"Refused with {sc} — often bot protection, verify by hand"
    if sc in TRANSIENT:
        return "unknown", f"Server returned {sc} every attempt — transient, re-check"
    if sc >= 400:
        return "broken", (f"Redirect chain ({hops} hop{'s' if hops > 1 else ''}) ends on {sc}"
                          if hops else f"Dead — {sc}")
    if 300 <= sc < 400:
        return "broken", f"Redirects ({sc}) with no destination"
    fin = (res.get("final_url") or "").lower().split("?")[0]
    if hops and fin.endswith(ASSET_EXT):
        return "asset", f"Redirects to a file, not a page ({fin.rsplit('.', 1)[-1]})"
    if hops:
        return "redirect", f"Works, but via {hops} redirect{'s' if hops > 1 else ''}"
    return "ok", "Resolves 200"


def check_links(crawl: dict, workers: int) -> dict:
    known = {p["url"]: p for p in crawl["pages"]}
    by_target: dict[str, list] = defaultdict(list)
    for l in crawl["links"]:
        if not l["is_internal"]:
            continue
        t = l["target_url"]
        low = t.lower().split("?")[0]
        if any(s in t.lower() for s in SYSTEM_SUBSTR) or low.endswith(ASSET_EXT):
            continue
        # Only targets we did not successfully crawl are suspect. Anything we
        # already fetched at 200 needs no second request.
        if known.get(t, {}).get("status_code") == 200:
            continue
        by_target[t].append(l["source_url"])

    targets = list(by_target)
    out = {"broken": [], "redirects": [], "blocked": [], "unknown": [],
           "asset_redirects": [], "checked": len(targets)}
    if not targets:
        return out

    print(f"  resolving {len(targets)} suspect link targets…", flush=True)
    resolved = {}
    with cf.ThreadPoolExecutor(max_workers=workers) as ex:
        for u, r in zip(targets, ex.map(resolve, targets)):
            resolved[u] = r
    # serial retry for anything unresolved — concurrency throttling is not a verdict
    for u, r in list(resolved.items()):
        if not r.get("final_status"):
            resolved[u] = resolve(u)
            time.sleep(0.3)

    key = {"broken": "broken", "redirect": "redirects", "blocked": "blocked",
           "unknown": "unknown", "asset": "asset_redirects"}
    for t, r in resolved.items():
        b, label = verdict(r)
        if b == "ok":
            continue
        srcs = sorted(set(by_target[t]))
        out[key[b]].append({"target_url": t, "label": label, "sources": srcs[:10],
                            "source_count": len(srcs), "chain": [s for _, s in r["chain"]],
                            "final_status": r["final_status"], "final_url": r["final_url"]})
    for k in key.values():
        out[k].sort(key=lambda x: -x["source_count"])
    return out


# ─────────────────────────────────────────────────────────────── detectors ──

def page_issues(p: dict) -> list[dict]:
    out = []
    add = lambda c, l, s: out.append({"code": c, "label": l, "severity": s})
    sc = p.get("status_code") or 0
    url = p["url"]
    title = (p.get("title") or "").strip()
    meta = (p.get("meta_description") or "").strip()
    h1s = p.get("h1s") or []
    wc = p.get("word_count") or 0
    rob = (p.get("robots_meta") or "").lower()
    canon = p.get("canonical") or ""
    content = not is_exempt(url)

    if sc == 0:
        add("unreachable", "Page could not be fetched", "warning"); return out
    if sc >= 500:
        add("5xx", f"Server error ({sc})", "critical"); return out
    if sc >= 400:
        add("4xx", f"Broken page ({sc})", "critical"); return out

    if "noindex" in rob:
        add("noindex", "Blocked from indexing (noindex)", "warning")
    if "nofollow" in rob:
        add("nofollow", "Links not followed (nofollow)", "notice")

    self_canon = (not canon) or canon.rstrip("/") == url.rstrip("/")
    if not self_canon:
        add("canonicalised", f"Canonical points elsewhere ({canon})", "notice")

    if not title:
        add("no_title", "Missing title tag", "warning")
    elif len(title) > 60:
        add("title_long", f"Title too long ({len(title)} chars)", "notice")
    elif len(title) < 15:
        add("title_short", f"Title too short ({len(title)} chars)", "notice")

    if content and self_canon:
        if not meta:
            add("no_meta", "Missing meta description", "warning")
        elif len(meta) > 160:
            add("meta_long", f"Meta description too long ({len(meta)} chars)", "notice")
        if not h1s:
            add("no_h1", "Missing H1", "warning")
        elif len(h1s) > 1:
            add("multi_h1", f"Multiple H1s ({len(h1s)})", "notice")
        elif title and h1s[0].strip().lower() == title.lower():
            add("h1_eq_title", "H1 duplicates the title", "notice")
        if wc < 150:
            add("thin", f"Thin content ({wc} words)", "warning")
        if not canon:
            add("no_canonical", "Missing canonical tag", "notice")

    ic, miss = p.get("image_count") or 0, p.get("images_missing_alt") or 0
    if ic and miss >= 5 and miss / ic >= 0.30:
        add("alt", f"{miss} of {ic} images missing alt ({round(100*miss/ic)}%)", "notice")
    if (p.get("page_bytes") or 0) > 3_000_000:
        add("large_page", f"Large page ({round(p['page_bytes']/1e6,1)} MB)", "notice")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="Turn a crawl into ranked findings.")
    ap.add_argument("crawl_json")
    ap.add_argument("--out", default="data/findings.json")
    ap.add_argument("--orphan-folders", default="", help="comma list, e.g. /blog,/features")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--skip-link-check", action="store_true")
    a = ap.parse_args()

    crawl = json.loads(Path(a.crawl_json).read_text())
    pages = crawl["pages"]
    truncated = crawl.get("stats", {}).get("hit_page_cap")

    code_urls: dict[str, list] = defaultdict(list)
    labels, sevs = {}, {}
    for p in pages:
        for i in page_issues(p):
            code_urls[i["code"]].append(p["url"])
            labels[i["code"]] = i["label"].split(" (")[0]
            sevs[i["code"]] = i["severity"]

    links = ({"broken": [], "redirects": [], "blocked": [], "unknown": [],
              "asset_redirects": [], "checked": 0, "skipped": True}
             if a.skip_link_check else check_links(crawl, a.workers))

    # Orphans: only meaningful on a complete crawl.
    want = [f.strip() for f in a.orphan_folders.split(",") if f.strip()]
    orphans, orphan_note = [], ""
    if truncated:
        orphan_note = ("crawl hit its page cap, so inbound-link counts are incomplete — "
                       "orphans not reported. Re-crawl with a higher --max-pages.")
    else:
        for p in pages:
            if p.get("status_code") != 200 or is_exempt(p["url"]):
                continue
            if (p.get("inbody_links_in") or 0) == 0 and p["url"] != crawl["start_url"]:
                if not want or folder_of(p["url"]) in want:
                    orphans.append(p["url"])

    findings = {
        "domain": crawl.get("domain"), "crawled_at": crawl.get("crawled_at"),
        "pages_crawled": len(pages), "truncated_crawl": bool(truncated),
        "issue_counts": {k: len(v) for k, v in sorted(
            code_urls.items(), key=lambda kv: -len(kv[1]))},
        "severity_totals": dict(Counter(
            sevs[c] for c, u in code_urls.items() for _ in u)),
        "codes": {c: {"label": labels[c], "severity": sevs[c], "urls": u}
                  for c, u in code_urls.items()},
        "links": links,
        "orphans": {"folders": want or "all", "urls": orphans, "note": orphan_note},
    }
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(findings, indent=1))

    print(f"\n{len(pages)} pages · "
          f"{findings['severity_totals'].get('critical',0)} critical · "
          f"{findings['severity_totals'].get('warning',0)} warnings · "
          f"{findings['severity_totals'].get('notice',0)} notices")
    if not a.skip_link_check:
        print(f"links: {len(links['broken'])} broken · {len(links['redirects'])} redirecting"
              f" · {len(links['unknown'])} unverifiable")
    if orphan_note:
        print(f"NOTE: {orphan_note}")
    print(f"-> {out}")


if __name__ == "__main__":
    main()
