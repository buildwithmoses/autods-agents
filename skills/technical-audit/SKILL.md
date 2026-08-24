---
name: technical-audit
description: Run the technical SEO audit for an AutoDS site — crawl, then the ranked findings list covering broken links, redirect chains, orphan pages, canonicals, indexing, page speed and metadata. Use when someone asks for a technical audit, a site crawl, "what's broken on the site", broken/dead links, redirect problems, orphan pages, canonical or noindex issues, Core Web Vitals, or wants the Technical report or its spreadsheet export.
---

# Technical Audit

Crawls the site and turns it into one ranked work list. Everything below runs through the
**AirSEO** MCP server — see `CONNECTIONS.md` at the repo root if a tool is missing.

`workspace` is the tenancy key on every call. For AutoDS it is `autods`.

## The order that matters

A crawl is the input to everything else. Never skip to the report on a stale crawl and
present it as current — check `seo_status` first.

1. **`seo_status(workspace)`** — how fresh is what we know? Shows the last crawl, whether
   GSC data is loaded, and what's missing. Read this before anything else.
2. **`seo_crawl_site(workspace)`** — the crawl. Blocking, and genuinely slow (AutoDS runs
   20-40 minutes on ~2,800 URLs). Only re-crawl when the site has actually changed;
   everything downstream reads the stored run.
3. **`seo_check_links(workspace, full=True)`** — re-resolves link targets with redirects
   disabled. Takes a few minutes. **This is what separates a dead link from one that merely
   redirects**, and without it the report only re-checks what the crawler already suspected.
4. **`seo_report(workspace, report_type="technical")`** — the audit as Markdown.

## Reading the findings

The report splits into **Issues** (something is broken), **Warnings** (works, but costs you)
and **Notes** (housekeeping). That split is the point — do not flatten it back into one list
when you summarise.

The distinction people get wrong:

| Finding | What it means | Severity |
|---|---|---|
| Broken link | Target 404s, or a redirect chain ends on one | Issue — red |
| Link to a redirect | Target 301s to a live page. It **works** | Warning — yellow |
| Couldn't verify | We got no answer. Says nothing about the page | Note |

Never report "couldn't verify" as broken. A throttled request is a fact about our check,
not about their site.

## Supporting tools

- `seo_crawl_health(workspace)` — detector counts bucketed by severity
- `seo_index_status(workspace)` — Google's own coverage verdicts (needs GSC)
- `seo_speed(workspace)` — Core Web Vitals, real-user field data where it exists
- `seo_link_equity(workspace)` — starved pages, hoarders, PageRank over the link graph
- `seo_change_events(workspace)` — what changed since the last crawl
- `seo_page_history(workspace, url)` — one URL across every run

## Tuning what gets reported

- `seo_set_orphan_folders(workspace, ["/blog"])` — an unlinked `/about` is normal; an
  unlinked blog post is lost traffic. Scope orphans to the folders that matter.
- `seo_set_excluded_pages(workspace, ["/authors/"])` — paths whose findings never appear.

## Rules

- **Never re-crawl to "refresh" a report.** Reports render from stored runs. Re-crawling
  costs 30+ minutes and changes nothing about a site that hasn't changed.
- **Page speed needs its collectors to have run.** If the speed finding is missing, the CrUX
  and PageSpeed caches are empty — say so rather than reporting the site as fast.
- **Quote counts, not vibes.** "70 dead targets linked from 237 places" beats "several
  broken links".
