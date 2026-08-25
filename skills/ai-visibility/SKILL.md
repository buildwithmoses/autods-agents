---
name: ai-visibility
description: Measure how ChatGPT, Claude, Gemini, Perplexity and Google AI Overviews answer for a brand — mention rate, citation rate, share of voice, competitor tally, and the prompts where rivals appear and you don't. Use for AEO, GEO, AI visibility, LLM or AI-search presence, AI Overviews, "do the AI models recommend us", or when someone wants an AI visibility scan.
---

# AI Visibility (AEO / GEO)

Asks the AI engines real buyer questions and counts who gets named. One script,
`scripts/aivis.py`, reaching every engine through DataForSEO on the client's own account.

**This one costs money on every run.** Read the cost section before scanning.

## One pipeline, two cuts

| | Engines | The question |
|---|---|---|
| **AEO** | Perplexity, Google AI Overviews | Is your URL the cited **source**? |
| **GEO** | ChatGPT, Claude, Gemini | Are you **named** at all? |

Same scan, two views of it. Not two systems.

## Run it

```bash
export DATAFORSEO_USERNAME=... DATAFORSEO_PASSWORD=...

python scripts/aivis.py prompts.csv \
  --brand "AutoDS" \
  --competitors "dsers,spocket,zendrop,cjdropshipping" \
  --domain autods.com \
  --out data/aivis.json
```

`prompts.csv` needs a `prompt` column. These are **buyer questions** — "best dropshipping
software" — not keywords. Fifty good prompts beat five hundred padded ones.

The script prints the call count, a cost estimate and your balance, then waits for
confirmation. **Always run `--limit 5` first** on a new prompt set to see real answers
before committing to the whole thing.

## Cost

Roughly **$0.05–0.07 per prompt** across all five surfaces at one sample. Fifty prompts is
about $3; two hundred is about $12.

`--samples` multiplies that directly. It defaults to **1**. At one sample a rate across the
whole set is still a rate, but a single prompt flipping between runs is as likely to be model
variance as a real change — read the set, not the flip.

The script reports what it actually spent, taken from the API's own per-task cost. Trust that
number over the pre-run estimate.

## Fidelity — say this out loud

It samples the **cheapest** web-search-capable model on each engine, because flagships cost
up to 300× more per answer. A client on ChatGPT Plus is not seeing the surface you measured.
State that when presenting results rather than letting them assume otherwise.

## Reading the output

- **Mention rate** — share of answers naming the brand
- **Citation rate** — share where one of your URLs is a source. Always lower than mention
- **Share of voice** — your mentions against every competitor mention
- **Mention gap** — prompts where rivals appear and you don't. **This is the work list**

Matching is a plain word-boundary regex, no model in the measurement path, so every number
can be checked by hand against `rows` in the output JSON.

## Rules

- **Test with `--limit` before a full run.** A bad prompt set costs the same as a good one.
- **Report rates, not booleans.** "Named in 36 of 54 answers", never "we're visible".
- **The competitor list is an input.** Only names you pass in get tallied — if a rival is
  missing from the results, check you passed it.
- **Never re-run a scan to re-read the numbers.** The output JSON has everything; reading it
  is free.
