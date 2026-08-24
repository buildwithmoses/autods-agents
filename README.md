# AutoDS Agents

The AirTrigger SEO agents, packaged as Claude Code skills. Three skills covering the four
report surfaces, driving one MCP server.

Start with **[CONNECTIONS.md](CONNECTIONS.md)** — nothing runs until the accounts are wired.

## The skills

| Skill | Replaces | Ask it for |
|---|---|---|
| **[technical-audit](skills/technical-audit/SKILL.md)** | Technical agent | crawl, broken links, redirects, orphans, canonicals, indexing, speed |
| **[page-and-link-audit](skills/page-and-link-audit/SKILL.md)** | On-page + Off-page agents | keyword allocation, page scores, rewrites, backlinks, toxicity |
| **[ai-visibility](skills/ai-visibility/SKILL.md)** | AEO / GEO agent | mention rate, citations, share of voice, the mention gap |

## Install

Copy the skills where Claude Code will find them:

```bash
cp -r skills/* ~/.claude/skills/          # available everywhere
# or
cp -r skills/* /path/to/project/.claude/skills/   # this project only
```

Then wire the AirSEO MCP server — see [CONNECTIONS.md](CONNECTIONS.md#1-airseo-mcp-server--required-for-everything).

Skills load by description, so you don't invoke them by name. "What's broken on autods.com?"
reaches `technical-audit` on its own.

## How the four reports relate

One crawl feeds the technical and on-page agents. Off-page and AI visibility each stand
alone on their own DataForSEO calls.

```
seo_crawl_site ──┬──> technical-audit ──> report_type="technical"
                 └──> on-page agent   ──> report_type="onpage"

seo_offpage_audit ──> off-page        ──> report_type="offpage"
seo_geo_scan      ──> ai-visibility   ──> seo_geo_visibility
```

`report_type="actions"` collapses the first three into one ranked work list, each row tagged
with who does it and whether it needs publishing.

## Three things that will bite you

**Reports are cached; audits are not.** `seo_report` serves stored results and never
re-spends. Re-running the audit is what refreshes it — so don't re-crawl to "refresh a
report", and don't re-run an off-page audit to look at one you already have.

**Two of the surfaces cost money per run.** Off-page is ~$0.21. AI visibility is $0.0554 per
prompt per sample and scales with both. The crawl, the technical audit and the on-page audit
are free at the margin.

**Severity is information.** A 404 and a link that redirects are not the same finding, and a
target we couldn't reach is neither. Keep them apart when you summarise — collapsing them is
how a client gets told 77 links are broken when the page is fine.

## Workspaces

Every call takes a `workspace`. It's the tenancy key: config, crawls, audits and reports are
all scoped to it, and credentials belong to it. AutoDS is `autods`.
