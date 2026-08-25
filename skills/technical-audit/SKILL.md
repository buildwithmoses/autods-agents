---
name: technical-audit
description: Run a technical SEO audit on a website — crawl it, then produce a ranked findings report covering broken links, redirect chains, orphan pages, canonicals, noindex, titles, metas, H1s and alt text. Use when someone asks for a technical audit or site crawl, "what's broken on the site", broken or dead links, redirect problems, orphan pages, canonical or indexing issues, or wants the technical report or its spreadsheet.
---

# Technical Audit

Self-contained. Three scripts in this repo, no SEO vendor, no API key, no account.
The only cost is the time the crawl takes.

## Run it

```bash
python scripts/crawl.py  https://www.example.com --out data/crawl.json --max-pages 2000
python scripts/audit.py  data/crawl.json --out data/findings.json --orphan-folders /blog
python scripts/report.py data/findings.json --out reports/technical.html
```

That writes a standalone HTML report plus a CSV with one row per affected URL — the
spreadsheet a developer can work straight from.

First run on an unfamiliar site: use `--max-pages 50` to confirm it crawls before
committing to the full run.

## What each step does

**`crawl.py`** — breadth-first, same domain only. Records status, title, meta, headings,
word count, canonical, robots meta, images missing alt, and every internal link **with its
placement** (body / nav / footer). Placement is what makes the orphan check meaningful: a
link in the menu appears on every page and says nothing about which page matters.

Useful flags: `--max-pages` (default 500), `--workers` (default 6), `--delay` to be gentle,
`--ignore-robots` only with the site owner's say-so.

**`audit.py`** — runs the detectors, then **re-resolves every suspect link target with
redirects disabled**. That second pass is the whole point: it is what separates a dead link
from one that merely redirects, and the crawler cannot tell them apart because it follows
redirects and only records where it landed.

**`report.py`** — renders the HTML and the CSV. Issues, warnings and notes stay in separate
sections.

## Reading the findings

| Bucket | Means | Severity |
|---|---|---|
| Broken link | 404, or a redirect chain ending on one | Issue — red |
| Link to a redirect | 301 to a live page. It **works** | Warning — yellow |
| Refused (401/403) | Usually bot protection, not a fault | Warning — verify by hand |
| Couldn't verify | No answer after retries. Says nothing about the page | Note |

**Never report the last two as broken.** A throttled request is a fact about our check, not
about their site. The script already separates them — don't collapse them when you summarise.

## Two guards that will save you

**Orphans are suppressed on a truncated crawl.** If the crawl hit its page cap, "no inbound
links" usually means "we stopped before finding them". The report says so instead of listing
false orphans. Raise `--max-pages` and re-crawl to get real ones.

**Scope orphans to folders that matter.** `--orphan-folders /blog,/features`. An unlinked
`/about` is normal; an unlinked blog post is lost traffic.

## Rules

- **Re-crawl only when the site changed.** `audit.py` and `report.py` re-run against a
  stored crawl in seconds. Re-crawling a large site is a long wait for identical output.
- **Quote counts, not vibes.** "70 dead targets linked from 237 places" beats "some broken
  links".
- **Say when coverage is partial.** If the crawl capped out, lead with that — a clean report
  on 40 of 2,800 pages is not a clean site.

## Page speed (optional)

Core Web Vitals are not in the crawl. If the **pagespeed** MCP server is connected, call
`analyze_page_speed` on the handful of pages that matter and add it to the summary. Without
it, say speed was not measured rather than implying the site is fast.
