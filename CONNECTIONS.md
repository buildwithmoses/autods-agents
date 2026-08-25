# What you need to connect

Short version: **Python and two libraries.** That runs the crawl, the technical audit and
the on-page audit. One optional account unlocks the other two surfaces.

Nothing here talks to a third-party SEO platform, and nothing phones home.

---

## 1. Python — required

Python 3.9+ and two packages:

```bash
pip install -r requirements.txt      # requests, beautifulsoup4
```

That is the entire requirement for:

- `scripts/crawl.py` — crawl any site
- `scripts/audit.py` — technical findings
- `scripts/onpage.py` — page-vs-keyword scoring
- `scripts/report.py` — HTML report + CSV

No API key, no account, no service to run. The only cost is the time a crawl takes.

---

## 2. DataForSEO — optional, needed for two things

One account covers **backlinks** and **all five AI engines**. We never call OpenAI,
Anthropic, Google or Perplexity directly — DataForSEO fronts every one of them, which is why
a single login is enough.

Sign up at [dataforseo.com](https://dataforseo.com), then:

```bash
export DATAFORSEO_USERNAME="you@example.com"
export DATAFORSEO_PASSWORD="..."
```

**This account gets billed.** Keep a balance on it — `aivis.py` shows your balance and the
call count before it spends anything.

| Without it | You lose |
|---|---|
| Off-page | backlinks, referring domains, toxicity — the whole surface |
| AI visibility | every engine. The scan cannot run at all |
| Technical / on-page | **nothing.** These never touch it |

### Optional: the DataForSEO MCP server

For backlinks there is no script — the API already returns what's needed, so the skill drives
the MCP server directly. Add to `.mcp.json`:

```json
{
  "mcpServers": {
    "dataforseo": {
      "command": "npx",
      "args": ["-y", "dataforseo-mcp-server"],
      "env": {
        "DATAFORSEO_USERNAME": "${DATAFORSEO_USERNAME}",
        "DATAFORSEO_PASSWORD": "${DATAFORSEO_PASSWORD}"
      }
    }
  }
}
```

AI visibility does **not** need this — `aivis.py` calls the API itself.

---

## 3. PageSpeed Insights — optional, for Core Web Vitals

Speed is not in the crawl. A free Google API key covers it:

```json
{
  "mcpServers": {
    "pagespeed": {
      "command": "npx",
      "args": ["-y", "pagespeed-insights-mcp"],
      "env": { "GOOGLE_API_KEY": "${PAGESPEED_API_KEY}" }
    }
  }
}
```

Free tier, generous quota. Without it, say speed was not measured — don't imply the site
is fast.

---

## 4. Google Search Console — optional

There is no integration. If you want traffic context, export the Performance report to CSV
from Search Console and hand it over — it can be read alongside the findings to rank them by
what actually earns clicks.

Deliberately kept manual: an OAuth integration is a lot of setup for something most audits
don't need.

---

## What each skill needs

| Skill | Python | DataForSEO | PageSpeed |
|---|---|---|---|
| `technical-audit` | required | — | optional, for speed |
| `page-and-link-audit` — on-page | required | — | — |
| `page-and-link-audit` — off-page | — | **required** | — |
| `ai-visibility` | required | **required** | — |

---

## What it costs to run

| Surface | Cost |
|---|---|
| Crawl, technical audit, on-page audit | **$0** |
| Off-page (backlink profile) | ~$0.20 per audit |
| AI visibility | ~$0.05–0.07 per prompt, per sample |

Fifty prompts monthly is around $3/month. Two hundred is around $12. Prompt count and sample
count move that number far more than how often you run it.

---

## First run

```bash
pip install -r requirements.txt

# 1. crawl small first, to prove it works on this site
python scripts/crawl.py https://www.example.com --out data/crawl.json --max-pages 50

# 2. then the real one
python scripts/crawl.py https://www.example.com --out data/crawl.json --max-pages 3000

# 3. findings, with orphans scoped to the folders that matter
python scripts/audit.py data/crawl.json --out data/findings.json --orphan-folders /blog

# 4. the report
python scripts/report.py data/findings.json --out reports/technical.html
```

Open `reports/technical.html` in a browser. The CSV beside it is one row per affected URL.

### Two things that will bite you

**A capped crawl suppresses orphan detection.** If the crawl stops at `--max-pages`, inbound
link counts are incomplete, so "no links to this page" usually means "we stopped early". The
report says so rather than listing false orphans. Raise the cap and re-crawl.

**Some sites block non-browser traffic.** If the crawl returns almost nothing, the site is
refusing the request rather than being empty. Try `--delay 0.5 --workers 2` first.
