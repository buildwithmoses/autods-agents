---
name: page-and-link-audit
description: Run the on-page and off-page SEO audits for an AutoDS site — keyword-to-page allocation, per-page on-page scoring, title/meta/H1/alt rewrites, and the backlink profile with toxicity scoring. Use when someone asks about on-page SEO, keyword allocation, page scores, titles, meta descriptions, headings, internal linking or anchors; or about backlinks, referring domains, toxic links, disavow, competitor link profiles, or wants the On-Page or Off-Page report.
---

# Page & Link Audit

Two agents, one skill: **on-page** (what's on the page and how it's linked internally) and
**off-page** (who links to the site from outside). Both run through the **AirSEO** MCP server.

`workspace` is the tenancy key. For AutoDS it is `autods`.

---

## Part 1 — On-page

On-page is keyword-driven. It audits a page **against the keyword it's supposed to rank
for**, so nothing runs until keywords are allocated to pages. That allocation is
human-in-the-loop by design — do not invent it.

### The sequence

1. **`seo_ingest_keywords(workspace, csv_text)`** — load the client's keyword list.
2. **`seo_keyword_pages(workspace)`** — the work list: what's allocated, what still needs a
   human decision.
3. For anything unallocated:
   - `seo_propose_allocation(workspace, keyword)` — crawl-based candidate pages
   - **Show the candidates and ask.** Then `seo_confirm_allocation(workspace, keyword, page_url)`
4. **`seo_audit_keywords(workspace)`** — audits every confirmed allocation in one run.
   Use `seo_audit_page(workspace, url)` for a single page.
5. **`seo_report(workspace, report_type="onpage")`** — the report.

### What it checks

Placement and internal linking first (click depth, inbound body links, anchor quality),
then the page itself (title, meta, H1, headings, keyword placement, content depth, schema,
alt text). Each page gets a 0-100 score.

**Orphan means no inbound *body* links.** Navigation doesn't rescue a page — a link every
page carries tells Google nothing about which page matters.

### Rewrites

`seo_generate_rewrites(workspace)` drafts replacement titles, metas and H1s for the pages
that scored badly. These are **drafts for a human**, never auto-published.

---

## Part 2 — Off-page

Deliberately thin. It reports the situation; it does not generate link-building plans.

1. **`seo_offpage_audit(workspace)`** — one run, one payload. Costs real DataForSEO money
   (~$0.21 for AutoDS: 8 tasks, one extra per competitor). Don't re-run it to refresh a report.
2. **`seo_report(workspace, report_type="offpage")`** — the report.

`seo_backlinks_summary(workspace, targets)` gives a quick bulk comparison without a full audit.

### Toxicity

Spam score runs 0-100 per referring domain:

| Band | Score | Read as |
|---|---|---|
| Toxic | 60+ | Review it |
| Potentially toxic | 30-59 | Worth a look |
| Clean | under 30 | Fine |

Gambling and adult referrers are a no regardless of score.

**Do not turn this into a disavow campaign.** Google ignores most spam automatically and
disavow barely moves the needle now. Treat toxicity as awareness, and as the evidence you'd
want if a manual action ever landed.

---

## Both reports

`seo_report(workspace, report_type=...)` serves the **cached** report — it never re-runs a
crawl or re-spends API units. Re-running the audit is what refreshes it.

Findings are split by severity, and every report exports one row per affected URL so it can
go straight to a developer.

## Rules

- **Never allocate a keyword to a page without asking.** The allocation is the whole basis
  of the on-page score; guessing it produces confident nonsense.
- **Off-page costs money on every run; on-page and the reports don't.**
- **Competitors come from the client's config**, not from your knowledge of the market.
  Check `seo_status` if the list looks wrong for the brand.
