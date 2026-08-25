# AutoDS Agents

SEO audits as Claude Code skills. Crawl a site, find what's broken, score pages against their
keywords, check the backlink profile, and measure how the AI engines answer for the brand.

Self-contained. The crawl, the technical audit and the on-page audit need **Python and two
libraries** — no SEO platform, no subscription, no service to run. One optional DataForSEO
account unlocks backlinks and AI visibility.

Start with **[CONNECTIONS.md](CONNECTIONS.md)**.

## The skills

| Skill | Ask it for | Costs |
|---|---|---|
| **[technical-audit](skills/technical-audit/SKILL.md)** | crawl, broken links, redirects, orphans, canonicals, metadata | free |
| **[page-and-link-audit](skills/page-and-link-audit/SKILL.md)** | page scores vs. keywords, rewrites · backlinks, toxicity | on-page free, off-page paid |
| **[ai-visibility](skills/ai-visibility/SKILL.md)** | mention rate, citations, share of voice, the mention gap | paid |

## Install

```bash
pip install -r requirements.txt
cp -r skills/* ~/.claude/skills/        # or <project>/.claude/skills/
```

Skills load from their description, so you don't call them by name. *"What's broken on
example.com?"* reaches `technical-audit` on its own.

## How it works

Four scripts, each reading the file the last one wrote:

```
crawl.py   →  crawl.json      every page + every link, with placement
audit.py   →  findings.json   detectors, then live re-checking of suspect links
report.py  →  report.html     standalone report + a developer CSV
onpage.py  →  onpage.json     page scored against its target keyword
aivis.py   →  aivis.json      the AI engines, asked and tallied
```

Everything is a file on disk. No database, no server, no login.

## Three things worth knowing

**A dead link and a redirect are different findings.** The crawler follows redirects, so it
only ever sees where a link landed. `audit.py` goes back and re-requests every suspect target
with redirects **off**, walking the chain hop by hop. That's what separates "this is 404" from
"this works but detours" — and a target that simply didn't answer is reported as neither.

**Orphan detection needs the sitemap.** A crawler that only follows links can never reach a
page nothing links to, so the pages you most want flagged are the ones it never sees.
`crawl.py` seeds from `sitemap.xml` first, then follows links. On a truncated crawl it
suppresses orphan findings entirely rather than reporting false ones.

**Keyword pairing is required input.** `onpage.py` scores a page against the keyword it is
meant to rank for. There is no default and no guess — scoring a page without knowing what
it's for produces confident nonsense.

## Limits

- **No JavaScript rendering.** The crawler reads server HTML. A fully client-rendered site
  needs a headless browser this repo deliberately doesn't ship.
- **No Search Console integration.** Export the Performance CSV by hand if you want traffic
  context.
- **Off-page has no script.** It drives the DataForSEO MCP server directly, because the API
  already returns exactly what the report needs.
