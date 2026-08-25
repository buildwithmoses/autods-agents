---
name: page-and-link-audit
description: Audit individual pages against their target keywords, and audit the site's backlink profile. Use for on-page SEO — titles, metas, H1s, headings, keyword placement, internal linking, anchor text, page scores, rewrites — and for off-page — backlinks, referring domains, toxic links, spam scores, disavow questions, competitor link profiles.
---

# Page & Link Audit

Two halves. **On-page** runs on the crawl this repo produces — free. **Off-page** needs the
DataForSEO MCP server and costs money per run.

---

## Part 1 — On-page

On-page scoring is only meaningful **against the keyword a page is supposed to rank for**.
Without that pairing you are just describing a page, not auditing it.

### The sequence

1. Crawl the site if you haven't: `python scripts/crawl.py <url> --out data/crawl.json`
2. **Get the target keyword for each page from the client.** Do not invent it. If they have
   no list, ask which pages matter and what each one is for.
3. Audit a page against its keyword:

```bash
python scripts/onpage.py data/crawl.json \
  --url https://www.example.com/blog/thing --keyword "target phrase"
```

Or a whole set from a CSV of `url,keyword` rows:

```bash
python scripts/onpage.py data/crawl.json --csv keywords.csv --out data/onpage.json
```

### What it scores

Placement first — click depth, inbound **body** links, anchor text quality — then the page
itself: keyword in title, H1, first paragraph, headings; title and meta length; content
depth; alt text. Each page gets 0–100 with the deductions itemised.

**Anchor text matters as much as link count.** Ten links all saying "click here" pass almost
no signal.

### Rewrites

The script drafts a replacement title, meta and H1 for anything scoring badly. These are
**drafts for a human**. Never present them as ready to publish, and never publish them.

---

## Part 2 — Off-page

Needs **DataForSEO** connected (see `CONNECTIONS.md`). Every call bills their account.

Use the MCP tools directly — there is no script for this, because DataForSEO already
returns exactly what's needed:

| Tool | Gives you |
|---|---|
| `backlinks_summary` | totals, referring domains, follow ratio, domain rank |
| `backlinks_referring_domains` | who links, with `backlinks_spam_score` |
| `backlinks_anchors` | how the web describes the site |
| `backlinks_backlinks` | individual links, with spam score per link |
| `backlinks_competitors` | overlapping link profiles |

Run `backlinks_summary` for the client **and** each competitor to build the benchmark — one
call each.

### Toxicity

Spam score is 0–100 per domain:

| Band | Score |
|---|---|
| Toxic | 60+ |
| Potentially toxic | 30–59 |
| Clean | under 30 |

Gambling and adult referrers are a no regardless of score.

**Don't turn this into a disavow campaign.** Google ignores most spam automatically and
disavow barely moves the needle now. Treat it as awareness, and as evidence if a manual
action ever lands.

---

## Rules

- **Never guess a keyword→page pairing.** It is the entire basis of the score.
- **On-page is free; every off-page call costs money.** Pull the backlink data once and work
  from it rather than re-querying.
- **A page can score well and still not rank.** On-page is necessary, not sufficient — say so
  rather than promising movement.
