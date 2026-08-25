#!/usr/bin/env python3
"""Render findings as a standalone HTML report and a developer spreadsheet.

    python scripts/report.py data/findings.json --out reports/technical.html

The HTML is one self-contained file — no server, no build step. Open it, or mail
it. Issues, warnings and notes stay in separate sections because they are
different jobs: an issue means something is broken, a warning means it works and
is costing you.
"""
from __future__ import annotations

import argparse
import csv
import html
import json
from pathlib import Path

SEV_ORDER = {"critical": 0, "warning": 1, "notice": 2}

# Detector labels carry per-page detail ("28 of 83 images missing alt"), which is
# right on a page row and wrong as a section heading.
CODE_NAME = {
    "4xx": "Broken pages", "5xx": "Server errors", "noindex": "Noindex pages",
    "no_title": "Missing title tag", "title_long": "Titles too long",
    "title_short": "Titles too short", "no_meta": "Missing meta description",
    "meta_long": "Meta descriptions too long", "no_h1": "Missing H1",
    "multi_h1": "Multiple H1s", "h1_eq_title": "H1 duplicates the title",
    "thin": "Thin content", "no_canonical": "Missing canonical tag",
    "canonicalised": "Canonical points elsewhere", "alt": "Images missing alt text",
    "large_page": "Oversized pages", "nofollow": "Links not followed (nofollow)",
    "unreachable": "Pages we could not fetch",
}


def plural(n: int, word: str) -> str:
    return word if n == 1 else word + "s"
SEV_CLASS = {"critical": "crit", "warning": "warn", "notice": "note"}

HELP = {
    "4xx": ("Dead pages waste crawl budget and send users nowhere.", "Redirect or remove."),
    "5xx": ("Server errors are invisible to users and crawlers alike.", "Fix or retire the URL."),
    "noindex": ("Pages telling Google not to index them.",
                "Confirm each is deliberate — paid landing pages usually are."),
    "no_title": ("With no title, Google writes one for you.", "Add a 40–60 character title."),
    "title_long": ("Titles past ~60 characters get truncated in results.", "Trim under 60."),
    "title_short": ("A short title wastes the strongest on-page signal.", "Expand to 40–60."),
    "no_meta": ("Google invents a snippet, which costs click-through.", "Write 70–160 characters."),
    "meta_long": ("Descriptions past ~160 characters get cut.", "Trim under 160."),
    "no_h1": ("No H1 means a weak topic signal.", "Add one descriptive H1."),
    "multi_h1": ("More than one H1 splits the topic signal.", "Keep one; demote the rest."),
    "h1_eq_title": ("An identical H1 wastes a second signal.", "Vary the phrasing."),
    "thin": ("Very short pages rarely satisfy a query.", "Expand or consolidate."),
    "no_canonical": ("Google picks for you once duplicates exist.", "Add a self-canonical."),
    "canonicalised": ("This page consolidates into another URL.", "Confirm that is intended."),
    "alt": ("Missing alt loses image traffic and fails accessibility.", "Describe content images."),
    "large_page": ("Heavy pages hurt Core Web Vitals on mobile.", "Compress and trim."),
    "nofollow": ("Link equity stops flowing out of these pages.", "Remove unless deliberate."),
    "unreachable": ("We could not fetch these during the crawl.", "Re-check by hand."),
}

CSS = """
:root{--bg:#f9fafb;--surface:#fff;--sunk:#f2f4f7;--line:#eaecf0;--ink:#101828;
--ink2:#475467;--ink3:#667085;--accent:#16543c;--crit:#d92d20;--crit-bg:#fef3f2;
--crit-ink:#b42318;--warn:#eab308;--warn-bg:#fefce8;--warn-ink:#7d6a00;--note:#667085;
--note-bg:#f2f4f7;--note-ink:#475467;--good:#17b26a;--good-bg:#ecfdf3;--good-ink:#067647;
--sans:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;
--mono:ui-monospace,'SF Mono',Menlo,Consolas,monospace}
@media(prefers-color-scheme:dark){:root:not([data-theme=light]){--bg:#0e1210;--surface:#141a17;
--sunk:#1a221e;--line:#252f2a;--ink:#eef3f0;--ink2:#a8b8ae;--ink3:#7d8d84;--accent:#9ed3b6;
--crit:#f97066;--crit-bg:#2a1614;--crit-ink:#fda29b;--warn:#facc15;--warn-bg:#2a2707;
--warn-ink:#fde047;--note:#7d8d84;--note-bg:#1a221e;--note-ink:#a8b8ae;--good:#47cd89;
--good-bg:#0f2a1c;--good-ink:#75e0a7}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font-family:var(--sans);font-size:15px;
line-height:1.6;-webkit-font-smoothing:antialiased}
.wrap{max-width:860px;margin:0 auto;padding:0 22px 72px}
header{padding:40px 0 20px}
.eyebrow{font-family:var(--mono);font-size:11px;font-weight:600;letter-spacing:.08em;
text-transform:uppercase;color:var(--accent)}
h1{font-family:var(--mono);font-size:clamp(26px,5vw,38px);font-weight:600;letter-spacing:-.02em;margin:6px 0 0}
.meta{margin-top:10px;font-family:var(--mono);font-size:12.5px;color:var(--ink3);
display:flex;flex-wrap:wrap;gap:4px 16px}
.readout{display:flex;flex-wrap:wrap;gap:10px;margin-top:22px}
.tile{flex:1;min-width:150px;background:var(--surface);border:1px solid var(--line);
border-radius:12px;padding:16px 18px}
.tile .k{font-family:var(--mono);font-size:10.5px;letter-spacing:.06em;text-transform:uppercase;color:var(--ink3)}
.tile .v{font-family:var(--mono);font-size:30px;font-weight:600;margin-top:6px;
font-variant-numeric:tabular-nums;line-height:1}
.v.crit{color:var(--crit-ink)}.v.warn{color:var(--warn-ink)}.v.note{color:var(--note-ink)}
.group{margin-top:34px;border:1px solid var(--line);border-left-width:3px;border-radius:12px;
padding:4px 20px 10px;background:var(--surface)}
.group.crit{border-left-color:var(--crit)}.group.warn{border-left-color:var(--warn)}
.group.note{border-left-color:var(--note)}
.ghead{padding:16px 0 10px}
.ghead h2{font-size:18px;margin:0}
.ghead p{margin:4px 0 0;font-size:13px;color:var(--ink3)}
.find{border-top:1px solid var(--line);padding:15px 0;display:grid;
grid-template-columns:1fr auto;gap:4px 14px}
.find:first-of-type{border-top:0}
.find h3{font-size:15px;font-weight:600;margin:0;display:flex;gap:9px;align-items:center;flex-wrap:wrap}
.find p{margin:5px 0 0;font-size:13.5px;color:var(--ink2)}
.count{font-family:var(--mono);font-size:19px;font-weight:600;font-variant-numeric:tabular-nums;
text-align:right;white-space:nowrap}
.count small{display:block;font-size:11px;color:var(--ink3);font-weight:400}
.tag{font-family:var(--mono);font-size:9.5px;font-weight:700;letter-spacing:.04em;
text-transform:uppercase;padding:2px 7px;border-radius:5px}
.tag.crit{background:var(--crit-bg);color:var(--crit-ink)}
.tag.warn{background:var(--warn-bg);color:var(--warn-ink)}
.tag.note{background:var(--note-bg);color:var(--note-ink)}
details{grid-column:1/-1;margin-top:8px}
summary{cursor:pointer;font-size:13px;color:var(--ink3)}
summary:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.ev{margin-top:9px;padding-top:9px;border-top:1px dashed var(--line)}
.fix{font-size:13.5px;color:var(--good-ink);margin:0 0 8px}
ul.urls{list-style:none;margin:0;padding:0;max-height:320px;overflow-y:auto;
display:flex;flex-direction:column;gap:4px}
ul.urls li{font-size:12.5px}
code{font-family:var(--mono);font-size:.85em;background:var(--sunk);padding:1px 5px;
border-radius:5px;word-break:break-all}
.hop{font-family:var(--mono);font-size:10px;font-weight:700;padding:1px 5px;border-radius:4px;
background:var(--note-bg);color:var(--note-ink);margin-right:2px}
.hop.bad{background:var(--crit-bg);color:var(--crit-ink)}
.hop.mid{background:var(--warn-bg);color:var(--warn-ink)}
.hop.ok{background:var(--good-bg);color:var(--good-ink)}
.callout{background:var(--warn-bg);color:var(--warn-ink);border-radius:10px;padding:12px 15px;
font-size:13px;margin-top:16px}
footer{margin-top:44px;padding-top:18px;border-top:1px solid var(--line);
font-family:var(--mono);font-size:11.5px;color:var(--ink3)}
@media print{.group{break-inside:avoid}details{display:block}ul.urls{max-height:none}}
"""


def esc(s) -> str:
    return html.escape(str(s), quote=True)


def hops_html(chain) -> str:
    cls = lambda s: "bad" if (s >= 400 or s == 0) else ("mid" if 300 <= s < 400 else "ok")
    return "".join(f'<span class="hop {cls(s)}">{s or "×"}</span>' for s in chain)


def link_list(items, n=15) -> str:
    out = ""
    for b in items[:n]:
        out += (f'<li><code>{esc(b["target_url"])}</code> {hops_html(b["chain"])}'
                f'<br><span style="color:var(--ink3);font-size:11.5px">{esc(b["label"])} · '
                f'linked from {b["source_count"]} page(s)</span></li>')
    if len(items) > n:
        out += f'<li style="color:var(--ink3)">…and {len(items)-n:,} more</li>'
    return out or '<li style="color:var(--ink3)">none</li>'


def build(f: dict) -> tuple[str, list]:
    findings, rows = [], []
    L = f["links"]

    def add(fid, sev, title, line, why, fix, count, unit, ev, csv_rows):
        findings.append({"sev": sev, "title": title, "line": line, "why": why,
                         "fix": fix, "count": count, "unit": unit, "ev": ev})
        for u, detail in csv_rows:
            rows.append([sev, title.split(" — ")[0], u, detail, fix])

    if L["broken"]:
        n = sum(b["source_count"] for b in L["broken"])
        add("broken", "critical",
            f"Broken links — {len(L['broken'])} dead {plural(len(L['broken']), 'target')}",
            "Links that lead nowhere: a 404, or a redirect chain ending on one.",
            "Wastes crawl budget and sends real users to a dead end.",
            "Redirect each target to its best live equivalent, or remove the link.",
            n, "links", f'<ul class="urls">{link_list(L["broken"])}</ul>',
            [(b["target_url"], f'{b["label"]} · from {b["source_count"]} pages') for b in L["broken"]])
    if L["redirects"]:
        n = sum(b["source_count"] for b in L["redirects"])
        add("redirect", "warning", f"Links pointing at redirects — {len(L['redirects'])} "
            f"{plural(len(L['redirects']), 'target')}",
            "These links work. They just hop through a 301 first.",
            "Every hop costs a little link equity and speed. Untidy, not urgent.",
            "Repoint each link at the final destination URL.",
            n, "links", f'<ul class="urls">{link_list(L["redirects"])}</ul>',
            [(b["target_url"], f'{b["label"]} · from {b["source_count"]} pages') for b in L["redirects"]])
    if L.get("asset_redirects"):
        add("asset", "warning", f"Pages redirecting to a file — {len(L['asset_redirects'])} URLs",
            "These content URLs land on an image or PDF, which can never rank.",
            "Usually a broken media link; it surfaces indirectly as a missing H1.",
            "Point the URL at the real article, or retire it.",
            len(L["asset_redirects"]), "URLs",
            f'<ul class="urls">{link_list(L["asset_redirects"])}</ul>',
            [(b["target_url"], b["label"]) for b in L["asset_redirects"]])
    for bucket, sev, title, line in (
            ("blocked", "warning", "Refused our request", "401/403 — usually bot protection."),
            ("unknown", "notice", "Couldn't verify", "No answer from the site. Says nothing about the page.")):
        if L.get(bucket):
            add(bucket, sev,
                f"{title} — {len(L[bucket])} {plural(len(L[bucket]), 'target')}", line,
                "Listed separately on purpose: our failed request is not their broken link.",
                "Re-check by hand before acting.", len(L[bucket]), "targets",
                f'<ul class="urls">{link_list(L[bucket])}</ul>',
                [(b["target_url"], b["label"]) for b in L[bucket]])

    orph = f.get("orphans") or {}
    if orph.get("urls"):
        scope = orph["folders"] if orph["folders"] != "all" else "every folder"
        add("orphans", "warning",
            f"Orphaned pages — {len(orph['urls'])} {plural(len(orph['urls']), 'page')}",
            f"No other page links to these in body content ({scope}). Navigation doesn't count.",
            "Google reaches and weights pages largely through internal links.",
            "Add contextual links from relevant articles and hubs.",
            len(orph["urls"]), "pages",
            '<ul class="urls">' + "".join(
                f"<li><code>{esc(u)}</code></li>" for u in orph["urls"][:40]) + "</ul>",
            [(u, "orphan") for u in orph["urls"]])

    for code, data in sorted(f["codes"].items(), key=lambda kv: -len(kv[1]["urls"])):
        why, fix = HELP.get(code, ("Flagged by the crawl detectors.", "Review these pages."))
        name = CODE_NAME.get(code, data["label"].split(" (")[0])
        add(code, data["severity"],
            f"{name} — {len(data['urls']):,} {plural(len(data['urls']), 'page')}",
            why, why, fix, len(data["urls"]), "pages",
            '<ul class="urls">' + "".join(
                f"<li><code>{esc(u)}</code></li>" for u in data["urls"][:40]) + "</ul>",
            [(u, "") for u in data["urls"]])

    findings.sort(key=lambda x: (SEV_ORDER.get(x["sev"], 3), -x["count"]))
    return findings, rows


def render(f: dict, findings: list) -> str:
    sev = {s: sum(1 for x in findings if x["sev"] == s)
           for s in ("critical", "warning", "notice")}

    def group(sv, name, blurb):
        rows = [x for x in findings if x["sev"] == sv]
        if not rows:
            return ""
        body = ""
        for x in rows:
            body += (
                f'<div class="find"><div><h3><span class="tag {SEV_CLASS[sv]}">'
                f'{sv[:4].upper()}</span>{esc(x["title"])}</h3><p>{esc(x["line"])}</p>'
                f'<details><summary>Evidence &amp; affected URLs</summary><div class="ev">'
                f'<p class="fix"><b>Fix:</b> {esc(x["fix"])}</p>{x["ev"]}</div></details></div>'
                f'<div class="count">{x["count"]:,}<small>{esc(x["unit"])}</small></div></div>')
        return (f'<div class="group {SEV_CLASS[sv]}"><div class="ghead"><h2>{name}</h2>'
                f'<p>{blurb}</p></div>{body}</div>')

    warn = ""
    if f.get("truncated_crawl"):
        warn = ('<div class="callout"><b>Partial crawl.</b> The crawl stopped at its page cap, '
                'so this covers only part of the site and orphan pages are not reported. '
                'Re-run with a higher <code>--max-pages</code> for full coverage.</div>')
    note = (f.get("orphans") or {}).get("note")
    if note and not warn:
        warn = f'<div class="callout">{esc(note)}</div>'

    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Technical SEO Audit — {esc(f.get('domain',''))}</title><style>{CSS}</style></head><body>
<div class="wrap">
<header>
  <div class="eyebrow">Technical SEO audit</div>
  <h1>{esc(f.get('domain',''))}</h1>
  <div class="meta"><span><b>{f.get('pages_crawled',0):,}</b> pages crawled</span>
    <span>crawled <b>{esc((f.get('crawled_at') or '')[:10])}</b></span>
    <span><b>{f['links'].get('checked',0):,}</b> link targets re-checked</span></div>
  {warn}
  <div class="readout">
    <div class="tile"><div class="k">Issues</div><div class="v crit">{sev['critical']}</div></div>
    <div class="tile"><div class="k">Warnings</div><div class="v warn">{sev['warning']}</div></div>
    <div class="tile"><div class="k">Notes</div><div class="v note">{sev['notice']}</div></div>
  </div>
</header>
{group('critical','Issues','Something is actually broken. Fix these first.')}
{group('warning','Warnings',"Nothing is broken — these work, but they're costing you.")}
{group('notice','Notes','Housekeeping, once the above is clear.')}
<footer>Generated by autods-agents · crawl + live link resolution · no third-party SEO tool</footer>
</div></body></html>"""


def main() -> None:
    ap = argparse.ArgumentParser(description="Render findings as HTML + CSV.")
    ap.add_argument("findings_json")
    ap.add_argument("--out", default="reports/technical.html")
    ap.add_argument("--csv", default="")
    a = ap.parse_args()

    f = json.loads(Path(a.findings_json).read_text())
    findings, rows = build(f)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(f, findings))

    csv_path = Path(a.csv) if a.csv else out.with_suffix(".csv")
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["Severity", "Finding", "URL", "Detail", "Fix"])
        w.writerows(rows)

    print(f"{len(findings)} findings -> {out}")
    print(f"{len(rows):,} rows      -> {csv_path}")


if __name__ == "__main__":
    main()
