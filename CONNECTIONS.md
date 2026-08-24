# What you need to connect

Five skills' worth of agents run on **four** external accounts plus one service you host.
Nothing here works until these are wired.

Everything is scoped to a **workspace** — the tenancy key on every tool call. For AutoDS it
is `autods`. Credentials are per-workspace: you connect your own accounts and we hold no
keys.

---

## 1. AirSEO MCP server — required for everything

Every skill drives this. Without it the skills have nothing to call.

Add to `.mcp.json` in the project you're working from:

```json
{
  "mcpServers": {
    "AirSEO": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/lca-deepagents/python",
               "python", "-m", "lab.seo.server"]
    }
  }
}
```

Verify with `seo_status(workspace="autods")`. If that returns, you're connected.

The server needs two environment variables in `python/.env`:

| Variable | What it's for |
|---|---|
| `SUPABASE_URL` | the state store — crawls, audits, reports, prompts |
| `SUPABASE_SERVICE_ROLE_KEY` | service-role access to it |

---

## 2. DataForSEO — required for off-page and AI visibility

The single vendor behind every paid call. Backlinks, and **all** the AI engines — we never
call OpenAI, Anthropic, Google or Perplexity directly.

Connect it per-workspace through Composio (`ws-<workspace>`), or set env vars for local dev:

```
DATAFORSEO_USERNAME=...
DATAFORSEO_PASSWORD=...
```

**This is the account that gets billed.** Keep a balance on it — a scan pre-flights the
balance, but exhausting it mid-run loses samples you've already paid for.

| Without it | You lose |
|---|---|
| Off-page audit | backlinks, referring domains, toxicity — the whole report |
| AI visibility | every engine. The scan cannot run at all |

---

## 3. Google Search Console — strongly recommended

Connected via Composio as a per-workspace account. Supplies the truth the crawl can't see.

```
seo_ingest_gsc(workspace="autods", site_url="sc-domain:autods.com", days=28)
```

`site_url` must match GSC's own property format exactly — `sc-domain:autods.com` for a
domain property, `https://www.autods.com/` for a URL-prefix one.

Without it you lose Google's own indexing verdicts, the traffic ranking on the Priority tab,
and the branded/non-branded split. The technical audit still runs; it just can't tell you
which broken page actually earns clicks.

---

## 4. PageSpeed Insights — needed for Core Web Vitals

A free Google API key:

```
PAGESPEED_API_KEY=...
```

Feeds lab scores and real-user CrUX field data. **If this hasn't run, the page-speed finding
silently disappears from the technical report** — the report won't claim the site is fast,
but it won't mention speed at all. Check for it before concluding there's no speed problem.

---

## 5. LibreCrawl — the crawler, self-hosted

The only piece you run rather than connect. It produces every page snapshot and the internal
link graph, which is the input to the technical and on-page agents.

```
LIBRECRAWL_URL=http://127.0.0.1:8301
```

Free to run — it costs hosting, not per-crawl fees. A full AutoDS crawl takes 20-40 minutes
over roughly 2,800 URLs.

---

## What each skill needs

| Skill | AirSEO | LibreCrawl | GSC | PageSpeed | DataForSEO |
|---|---|---|---|---|---|
| `technical-audit` | required | required | recommended | for speed | — |
| `page-and-link-audit` — on-page | required | required | recommended | — | — |
| `page-and-link-audit` — off-page | required | — | — | — | **required** |
| `ai-visibility` | required | — | — | — | **required** |

Only the DataForSEO cells cost money per run. Everything else is free-tier APIs or your own
hosting.

---

## What it costs to run

Measured against live API calls on the AutoDS workspace:

| Module | Per run |
|---|---|
| Site crawl / technical / on-page | **$0** |
| Off-page audit | **$0.21** (8 DataForSEO tasks, +1 per competitor) |
| AI visibility | **$0.0554** per prompt per sample |

At 239 approved prompts and 1 sample that's **$13.25 a scan**, so roughly **$13.45/month**
run monthly, **$58** weekly, **$409** daily.

Prompt count and sample count move that number far more than cadence does.

---

## First-run checklist

1. `seo_status(workspace)` — confirms AirSEO is connected and shows what's missing
2. `seo_onboard_client(workspace, domain, brand_terms, competitors)` — the tenancy root.
   **`brand_terms[0]` is the name every report calls the client**, so get it right
3. `seo_ingest_gsc(...)` — if GSC is connected
4. `seo_crawl_site(workspace)` — long; go make coffee
5. `seo_check_links(workspace, full=True)` — then the technical report is meaningful

A workspace already onboarded to one domain will **refuse** a second one rather than quietly
overwrite it. That guard exists because onboarding a second brand into an occupied workspace
used to corrupt the first one silently.
