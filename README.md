# FeeTrace — Sentry Agent Tracing

FeeTrace reconciles marketplace payouts. Given a platform and a gross sale, it
looks up the current fee schedule and returns the net amount.

The planner is a **local deterministic planner**, not a paid model. Token counts
in this project are character-based estimates for that local planner; the run
cost is $0. This is stated plainly so the benchmark is not mistaken for paid
model usage.

## What Sentry showed

The first version looked healthy: no exceptions, successful tool calls, and a
complete span tree. It was still wrong on 16 of 24 sales because `lookup_fee`
returned the first matching catalog row — last year's fee schedule.

| metric | v1 | v2 |
|---|---:|---:|
| correct | 8/24 | 24/24 |
| estimated input tokens | 8,302 | 2,448 (-70.5%) |
| spans | 120 | 96 |
| tool calls | 48 | 24 |

The fix picks the row with the latest `effective_from`, sends a cached catalog
summary instead of the full catalog, performs one lookup per case, and uses
`Decimal` money math.

In the Sentry project `feetrace` (organization `StamfordZkc`), the Agents view
showed 48 agent runs and 72 tool calls — the full benchmark: 24 v1 runs plus
24 v2 runs, with 48 plus 24 `lookup_fee` calls. Every recorded span completed
without an error. Those Sentry-displayed totals match the local benchmark
totals above; the token counts remain character-based estimates.

## Run it

```bash
python3 agent.py
```

Without a DSN, the agent still runs locally and writes `results.json` plus the
offline span mirror `traces.jsonl`.

To send spans to your own Sentry project:

```bash
python3 -m pip install -r requirements.txt
SENTRY_DSN="your-own-dsn" python3 agent.py
```

Never commit a DSN or any other secret. This repository contains no DSN.

## Instrumentation

Manual Sentry GenAI spans:

- `gen_ai.invoke_agent` — root agent run
- `gen_ai.chat` — planner and answer steps, with estimated token usage
- `gen_ai.execute_tool` — `lookup_fee` tool calls

## Files

- `agent.py` — agent, tracer, benchmark runner
- `cases.json` — 24 reconciliation cases
- `catalog.json` — old and current fee rows for 6 platforms
- `demo.html` — static benchmark table
- `results.json` — benchmark output
- `traces.jsonl` — offline mirror of the span tree
- `test_agent.py` — regression tests

## Demo

Open `demo.html` in a browser, or view it through GitHub Pages / a static HTML
preview of this repository.
