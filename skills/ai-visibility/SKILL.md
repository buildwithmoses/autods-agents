---
name: ai-visibility
description: Measure how ChatGPT, Claude, Gemini, Perplexity and Google AI Overviews answer for an AutoDS brand — mention rate, citation rate, share of voice, competitor tally and the prompts where rivals appear and you don't. Use for AEO, GEO, AI visibility, LLM/AI search presence, "do the AI models recommend us", AI Overviews, or when someone wants the AI Visibility numbers or a new scan.
---

# AI Visibility (AEO / GEO)

Measures whether the AI engines name the brand when a buyer asks. Runs through the **AirSEO**
MCP server, on the client's own DataForSEO account.

`workspace` is the tenancy key. For AutoDS it is `autods`.

## One pipeline, two cuts

| | Engines | The question |
|---|---|---|
| **AEO** | Perplexity, Google AI Overviews | Is your URL the cited **source**? |
| **GEO** | ChatGPT, Claude, Gemini | Are you **named** at all? |

Same scan, two views. Don't describe them as separate systems.

## The sequence

1. **`seo_ingest_prompts(workspace, csv_text)`** — the prompt set. These are buyer questions
   ("best dropshipping software"), not keywords.
2. **`seo_prompts(workspace, approved_only=False)`** — review what's loaded.
3. **`seo_approve_prompts(workspace)`** — only approved prompts get scanned. This gate is
   what stops a scan spending money on junk.
4. **`seo_geo_scan(workspace)`** — the scan. **Costs real money.** See below.
5. **`seo_geo_visibility(workspace)`** — the numbers. Reads stored results, free to call.

## Cost — read before scanning

Measured, not estimated: **$0.0554 per prompt, per sample**, across all five surfaces.

At AutoDS's 239 approved prompts that is **$13.25 per scan** at the current 1 sample.
Monthly ≈ $13.45 all-in, weekly ≈ $58, daily ≈ $409.

`samples` defaults to `geo.DEFAULT_SAMPLES`, currently **1**. Every extra sample re-runs the
whole set against every engine and multiplies the bill.

Per-answer prices differ by ~300× between models — `gpt-4o-mini` at $0.00024 against
`claude-sonnet-5` at $0.07184. The scan deliberately samples cheap tiers. Say so when
presenting results: **a client on ChatGPT Plus is not seeing the surface we measured.**

Use `limit` to test with a handful of prompts before committing to the full set.

## Reading the numbers

- **Mention rate** — share of answers naming the brand
- **Citation rate** — share where one of your URLs is a source. Lower than mention, always
- **Share of voice** — your mentions against every competitor mention
- **Mention gap** — prompts where competitors appear and you don't. **This is the work list.**

At 1 sample, read movement **across the set**, not a single prompt flipping between runs —
one prompt changing is as likely to be model variance as a real change.

Competitors in the leaderboard are discovered from the answers themselves, not from a
configured list. The "you" row takes its name from the client's `brand_terms` — if it shows
the wrong brand, the config is wrong, not the scan.

## Rules

- **Never scan unapproved prompts.** The approval gate exists because the scan bills per prompt.
- **Never re-scan to refresh a report.** `seo_geo_visibility` reads stored results for free.
- **A rate is a rate; a boolean is a lie.** Report "named in 36 of 54 answers", not "we're visible".
- **Check the balance before a big run.** The scan pre-flights it, but a mid-run exhaustion
  loses samples you already paid for.
