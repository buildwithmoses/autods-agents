#!/usr/bin/env python3
"""Crawl a site into one JSON file. No accounts, no database, no API keys.

Breadth-first from the start URL, same registrable domain only. Stores what the
audits need: status, title, meta, headings, word count, canonical, robots meta,
images missing alt, and every internal link WITH ITS PLACEMENT (body / nav /
footer) — placement is what separates "linked from the menu on every page" from
"a real editorial link", and the orphan check is meaningless without it.

    python scripts/crawl.py https://www.example.com --out data/crawl.json

Depends on: requests, beautifulsoup4
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import re
import sys
import time
from collections import deque
from pathlib import Path
from urllib.parse import urljoin, urlparse, urldefrag
from urllib.robotparser import RobotFileParser
from xml.etree import ElementTree

import requests
from bs4 import BeautifulSoup

UA = {"User-Agent": "Mozilla/5.0 (compatible; AutoDS-SEO/1.0; +https://www.autods.com)"}
ASSET_EXT = (".js", ".css", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".ico",
             ".woff", ".woff2", ".ttf", ".pdf", ".mp4", ".zip", ".xml", ".json")


def reg_domain(url: str) -> str:
    host = (urlparse(url).netloc or "").lower().split(":")[0]
    return host[4:] if host.startswith("www.") else host


def norm(url: str) -> str:
    """Drop the fragment and any trailing slash so one page is one key."""
    url, _ = urldefrag(url)
    return url.rstrip("/") or url


def placement_of(tag) -> str:
    """Where the link sits. Walks ancestors — a link inside <nav> is navigation
    however deeply it is wrapped."""
    for parent in tag.parents:
        name = getattr(parent, "name", "") or ""
        if name in ("nav", "header"):
            return "nav"
        if name == "footer":
            return "footer"
        cls = " ".join(parent.get("class", []) or []) + " " + (parent.get("id") or "")
        low = cls.lower()
        if any(w in low for w in ("nav", "menu", "header", "breadcrumb")):
            return "nav"
        if "footer" in low:
            return "footer"
    return "body"


def parse(url: str, html: str, status: int, elapsed_ms: int) -> tuple[dict, list[dict]]:
    soup = BeautifulSoup(html, "html.parser")
    for junk in soup(["script", "style", "noscript"]):
        junk.decompose()

    title = (soup.title.string or "").strip() if soup.title and soup.title.string else ""
    md = soup.find("meta", attrs={"name": re.compile("^description$", re.I)})
    robots = soup.find("meta", attrs={"name": re.compile("^robots$", re.I)})
    canon = soup.find("link", attrs={"rel": re.compile("^canonical$", re.I)})
    h1s = [h.get_text(" ", strip=True) for h in soup.find_all("h1")]
    imgs = soup.find_all("img")
    text = soup.get_text(" ", strip=True)

    page = {
        "url": url,
        "status_code": status,
        "response_ms": elapsed_ms,
        "title": title,
        "meta_description": (md.get("content") or "").strip() if md else "",
        "robots_meta": (robots.get("content") or "").lower() if robots else "",
        "canonical": urljoin(url, canon.get("href")) if canon and canon.get("href") else "",
        "h1s": h1s,
        "h2_count": len(soup.find_all("h2")),
        "word_count": len(text.split()),
        "image_count": len(imgs),
        "images_missing_alt": sum(1 for i in imgs if not (i.get("alt") or "").strip()),
        "page_bytes": len(html.encode("utf-8", "ignore")),
        "schema_types": sorted({m.group(1) for m in re.finditer(
            r'"@type"\s*:\s*"([^"]+)"', html)}),
    }

    links = []
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if not href or href.startswith(("mailto:", "tel:", "javascript:", "#")):
            continue
        target = norm(urljoin(url, href))
        if urlparse(target).scheme not in ("http", "https"):
            continue
        links.append({
            "source_url": url,
            "target_url": target,
            "anchor_text": a.get_text(" ", strip=True)[:200] or "(no text)",
            "placement": placement_of(a),
            "is_internal": reg_domain(target) == reg_domain(url),
        })
    return page, links


def fetch(url: str, timeout: int):
    t0 = time.time()
    try:
        r = requests.get(url, headers=UA, timeout=timeout, allow_redirects=True)
        ms = int((time.time() - t0) * 1000)
        ctype = (r.headers.get("Content-Type") or "").lower()
        html = r.text if "html" in ctype else ""
        return r.status_code, html, ms, norm(r.url)
    except Exception as e:  # noqa: BLE001 — an unreachable page is data, not a crash
        return 0, "", int((time.time() - t0) * 1000), url


def sitemap_urls(start: str, timeout: int, cap: int = 20000) -> list[str]:
    """Every URL in the site's sitemaps, following <sitemapindex> one level.

    This is what makes orphan detection possible at all. A crawler that only
    follows links can never reach a page nothing links to — so the pages you most
    want flagged as orphans are exactly the ones it never sees. Seeding from the
    sitemap puts them in the queue; the inbound-link count then tells the truth."""
    found: list[str] = []
    seeds: list[str] = []
    try:
        r = requests.get(urljoin(start, "/robots.txt"), headers=UA, timeout=timeout)
        seeds += [l.split(":", 1)[1].strip() for l in r.text.splitlines()
                  if l.lower().strip().startswith("sitemap:")]
    except Exception:  # noqa: BLE001
        pass
    if not seeds:
        seeds = [urljoin(start, "/sitemap_index.xml"), urljoin(start, "/sitemap.xml")]

    seen_maps: set[str] = set()
    queue = list(seeds)
    while queue and len(found) < cap:
        sm = queue.pop(0)
        if sm in seen_maps:
            continue
        seen_maps.add(sm)
        try:
            r = requests.get(sm, headers=UA, timeout=timeout)
            if r.status_code != 200 or not r.text.strip():
                continue
            root = ElementTree.fromstring(r.content)
        except Exception:  # noqa: BLE001 — a malformed sitemap is not fatal
            continue
        tag = root.tag.split("}")[-1]
        locs = [e.text.strip() for e in root.iter()
                if e.tag.split("}")[-1] == "loc" and (e.text or "").strip()]
        if tag == "sitemapindex":
            queue.extend(l for l in locs if l not in seen_maps)
        else:
            found.extend(locs)
    return found


def crawl(start: str, max_pages: int, workers: int, delay: float,
          timeout: int, obey_robots: bool, use_sitemap: bool = True) -> dict:
    start = norm(start)
    root = reg_domain(start)

    # Fetch robots.txt with requests, NOT RobotFileParser.read(). read() uses
    # urllib, whose default user-agent is 403'd by most CDNs — and on a 403 the
    # parser sets disallow_all, so the crawler silently visits nothing and blames
    # robots.txt. Unreachable robots.txt means crawl (the standard reading), and
    # we say so rather than quietly stopping.
    rp = None
    robots_note = ""
    if obey_robots:
        try:
            r = requests.get(urljoin(start, "/robots.txt"), headers=UA, timeout=15)
            if r.status_code == 200 and r.text.strip():
                rp = RobotFileParser()
                rp.parse(r.text.splitlines())
            else:
                robots_note = f"robots.txt returned {r.status_code} — crawling everything"
        except Exception as e:  # noqa: BLE001
            robots_note = f"robots.txt unreachable ({type(e).__name__}) — crawling everything"
    if robots_note:
        print(f"  NOTE: {robots_note}", file=sys.stderr)

    allowed = lambda u: (rp.can_fetch(UA["User-Agent"], u) if rp else True)

    seen: set[str] = {start}
    queue: deque = deque([start])
    sitemap_seeded = 0
    if use_sitemap:
        for u in sitemap_urls(start, timeout):
            n = norm(u)
            if reg_domain(n) != root or n in seen:
                continue
            if n.lower().split("?")[0].endswith(ASSET_EXT):
                continue
            seen.add(n)
            queue.append(n)
            sitemap_seeded += 1
        print(f"  sitemap seeded {sitemap_seeded} URLs", file=sys.stderr)
    pages: dict[str, dict] = {}
    links: list[dict] = []
    skipped_robots = 0

    with cf.ThreadPoolExecutor(max_workers=workers) as ex:
        while queue and len(pages) < max_pages:
            batch = [queue.popleft() for _ in range(min(workers, len(queue)))]
            for url, (status, html, ms, final) in zip(batch, ex.map(
                    lambda u: fetch(u, timeout), batch)):
                page, found = parse(url, html, status, ms) if html else (
                    {"url": url, "status_code": status, "response_ms": ms, "title": "",
                     "meta_description": "", "robots_meta": "", "canonical": "",
                     "h1s": [], "h2_count": 0, "word_count": 0, "image_count": 0,
                     "images_missing_alt": 0, "page_bytes": 0, "schema_types": []}, [])
                if final != url:
                    page["redirected_to"] = final
                pages[url] = page
                links.extend(found)

                for l in found:
                    t = l["target_url"]
                    if not l["is_internal"] or t in seen or len(seen) >= max_pages * 4:
                        continue
                    if t.lower().split("?")[0].endswith(ASSET_EXT):
                        continue
                    seen.add(t)
                    if not allowed(t):
                        skipped_robots += 1
                        continue
                    queue.append(t)
            if delay:
                time.sleep(delay)
            print(f"  crawled {len(pages):>5} · queued {len(queue):>5}",
                  file=sys.stderr, flush=True)

    # inbound BODY links per page — the input to the orphan check
    inbody: dict[str, int] = {}
    for l in links:
        if l["is_internal"] and l["placement"] == "body":
            inbody[l["target_url"]] = inbody.get(l["target_url"], 0) + 1
    for u, p in pages.items():
        p["inbody_links_in"] = inbody.get(u, 0)

    return {
        "start_url": start, "domain": root,
        "crawled_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "pages": list(pages.values()), "links": links,
        "stats": {"pages": len(pages), "links": len(links),
                  "internal_links": sum(1 for l in links if l["is_internal"]),
                  "discovered": len(seen), "skipped_by_robots": skipped_robots,
                  "sitemap_seeded": sitemap_seeded,
                  "robots_note": robots_note,
                  "hit_page_cap": len(pages) >= max_pages},
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Crawl a site into one JSON file.")
    ap.add_argument("start_url")
    ap.add_argument("--out", default="data/crawl.json")
    ap.add_argument("--max-pages", type=int, default=500)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--delay", type=float, default=0.0, help="seconds between batches")
    ap.add_argument("--timeout", type=int, default=20)
    ap.add_argument("--ignore-robots", action="store_true")
    ap.add_argument("--no-sitemap", action="store_true",
                    help="link-following only; orphan detection becomes unreliable")
    a = ap.parse_args()

    print(f"crawling {a.start_url} (cap {a.max_pages})", file=sys.stderr)
    result = crawl(a.start_url, a.max_pages, a.workers, a.delay, a.timeout,
                   not a.ignore_robots, use_sitemap=not a.no_sitemap)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=1))

    s = result["stats"]
    print(f"\n{s['pages']} pages · {s['internal_links']:,} internal links -> {out}")
    if s["hit_page_cap"]:
        print(f"NOTE: stopped at the {a.max_pages}-page cap — raise --max-pages "
              f"for full coverage.")
    if s["skipped_by_robots"]:
        print(f"NOTE: {s['skipped_by_robots']} URLs skipped per robots.txt.")


if __name__ == "__main__":
    main()
