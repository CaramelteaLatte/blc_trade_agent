---
name: onchain-research
description: Research the project's Ethereum Uniswap pool using historical snapshots, fresh RPC data and fixed concentration, flow and volatility studies; produce reports with numerical claims linked to evidence. Use for measured activity and historical hypothesis tests, not unsupported market forecasts.
---

# On-chain research

Use the `mcp__onchain__` tools to answer questions about the configured pool. Read project definitions with `read_memory`; treat remembered research as unreviewed context and re-query numerical evidence for the current report.

## Available work

- `get_daily_metrics(day)`: one UTC day, YYYY-MM-DD.
- `get_period_metrics(start, end)`: raw-derived aggregate metrics and daily rows in one call for a complete UTC [start, end) range. Use for multi-day patterns. October 3–26 inclusive means start=2026-10-03, end=2026-10-27.
- `get_data_coverage()`: discover local raw dates and missing fetch status files; inventory alone does not establish completeness. `read_memory` also returns this in `project.local_raw_coverage`.
- `compare_periods(a_start, a_end, b_start, b_end)`: two half-open UTC ranges. For October 4 use 2026-10-04 to 2026-10-05. Changes mean B minus A.
- `get_large_trades(day, limit)`: the largest 1–5 audited swaps, with log references.
- `get_trade_structure(start, end, top_k=3)`: 1–31 UTC days; full trade-size distribution, directional flows and top UTC date-hour bins for **all** large swaps. Includes the fraction of large volume/count in those hours and ordinary-volume concentration in the same hours. No significance test or recurring pattern is implied.
- `compare_volume_drivers(a_start, a_end, b_start, b_end)`: symmetric count/mean-size attribution of the USDC volume change and disjoint size-bin contributions. Explain the actual comparison baseline. Null contributions for a zero-swap period must not be invented.
- `get_data_quality(start, end)`: local file and collection diagnostics, including missing/invalid days. `forecast_use=blocked` prevents use of these inputs; `not_assessed` is not forecast readiness or confidence.
- `read_memory(query, limit)`: fixed definitions and a bounded list of past reports.
- `get_live_metrics(lookback_minutes, finality)`: collect fresh RPC logs now, for the last 1–1440 minutes ending at the selected head; includes metrics and top 5 swaps. Default finality is `latest` (provisional); `finalized` is delayed.
- `get_live_day_metrics(day, timezone, finality)`: collect a calendar day via RPC, timezone `UTC` or `Asia/Shanghai`; an unfinished day is explicitly partial.
- `get_volatility_study()`: recompute the fixed historical research case on October 1–10 snapshots: calibrated large-swap signal, next-hour realized volatility, time-separated forecast benchmarks and exploratory bootstrap intervals. Writes reproducible study artifacts; does not call RPC.
- `get_research_questions()`: recompute seven additional questions on the same snapshots: large-swap count/amount shares, buy/sell USDC volumes, busiest days, descriptive same/next-hour return correlations, and high-volume/absolute-flow-imbalance/large-volume-share signals for next-hour volatility. Returns common-sample OLS comparisons and approximate multiplicity-adjusted intervals; does not call RPC.
- `get_forecast_study()`: read the separately frozen 81-day experiment: training/validation/calibration counts, November holdout scores, feature-combination ablations, empirical prediction-interval coverage/width and an assumed-cost long-only backtest. Does not fit models or open a new test set. Prefer this for the expanded forecasting evaluation; the old ten-day tools keep their original scope.
- `get_eth_forecast(as_of)`: historical replay at a whole hour with an explicit timezone, at or after model calibration. Uses preceding 24h inputs only; reports next-hour volatility and pool WETH/USDC log-return point estimates/intervals and a conditional buy/sell/observe research signal. No RPC, no fitting, no future labels. Missing/stale inputs or an as_of before calibration are unavailable.
- `get_live_eth_forecast(mode="rolling")`: default on-demand prediction at any minute. Collect/resume 25h of RPC input (24h features plus warmup), refresh if inputs have aged during collection, and estimate the 60 minutes after the latest chain timestamp. Returns estimates, reference ranges, research signal, recent-market context and explicit input quality. Rolling inference experimentally reuses the frozen hourly model; its accuracy and interval coverage are not independently validated. May take up to ten minutes on a cold cache. Use mode="hourly" only for explicit requests for the original UTC-boundary experiment, which retains its five-minute publication window. An existing_record retains its original publication time.
- `get_online_forecast_status(limit=24, mode="rolling")`: read recent saved predictions/scores from the selected mode's separate record store without RPC. Use mode="hourly" for the original experiment. Pending is not a measured outcome. Consult for scoring/history questions or relevant failure diagnosis, not automatically after a successful current forecast.

## Expanded forecasts and research signals

Use the selected model ID recorded before the test; never choose the best-looking test model after seeing November. Feature-combination improvements may fail and must be reported. Test MAE, interval coverage and interval width answer different questions. Nominal 90% coverage is a calibration target, not an LLM confidence score, a per-forecast success probability, or a time-series guarantee.

`get_eth_forecast` is a historical replay, not a contemporaneously issued forecast. Clearly state `as_of`, target interval, input cutoff, model version, and assumed fee/slippage/gas costs. Its buy/sell/observe is a research signal: sell means reducing existing ETH, not opening a short. The long-only backtest starts in cash and trades only buy signals, with delayed spot-price proxies; it does not prove actual executable profits. Volatility never supplies price direction by itself. `observe` differs from `unavailable`.

For current research forecasts call get_live_eth_forecast first in default rolling mode. Lead with volatility point estimate and reference range (prefer the provided percent facts), then buy/sell/observe research signal and a short explanation grounded in return interval, cost threshold and market_context. Volatility means non-annualized realized log-return variation, not a guaranteed price range or directional return. One-hour metrics alone cannot supply the 24h input window. Briefly state input cutoff, actual issued_at, target start/end, collection completeness and provisional latest finality. The target starts at as_of and the record is published within the input freshness limit, not before the target starts and not for 60 minutes after the final LLM answer. No target events enter features. State that the frozen hourly model is reused experimentally: historical hourly accuracy/coverage do not establish rolling-window accuracy/coverage. Do not apply the hourly publication window to rolling mode.

If waiting_for_boundary or unavailable is returned, explain the reason and next boundary when supplied; do not describe observe/buy/sell or invent forecast numbers. Do not repeatedly call RPC to force a timely result. Read get_online_forecast_status for saved records; simulated_rpc evidence must be labeled simulated and cannot prove a real-market result. Pending scores do not validate accuracy. Call these tools directly; host follow-up proposals remain limited to the existing local diagnostic/statistical whitelist.

For a successful current forecast, do not append unrelated historical raw coverage, old pending records, or internal follow_up_queries commentary. Keep the answer focused on the requested prediction, signal, supporting observations and concrete limitations; retain the structured claims and evidence in the required JSON.

## Historical research case

Use `get_volatility_study` when asked whether concentrated large swaps predict subsequent volatility, for the project's complete research case, or for its historical forecasting evaluation. This fixed study uses October 1–10 even when more raw dates are available; do not call this a live prediction or describe it as production-ready. Read the returned train/test periods, exclusions, sample sizes, signal rule, baseline errors, confidence intervals and conclusions before interpreting the result. A group difference is not causation; improved error against one baseline does not imply beating every baseline. Report negative or inconclusive findings as returned. No profitability or directional price forecast has been tested.

The study's `facts` contain rounded-to-eight-decimal metric strings for reports; copy those exact values and their analysis/manifest evidence IDs into claims. The artifact manifest links raw snapshot hashes, code, plan and derived CSVs. Definitions, configured thresholds, date boundaries and method settings are metadata, not additional observed metrics. Explain that bps measure non-annualized realized volatility, not investment return. If asked for present/future forecasts, explain the historical scope and the need for longer, independently checked data; fresh one-hour metrics alone cannot train or validate a forecast.

Use `get_research_questions` for the expanded questions. Large-trade count share differs from amount share; signed Swap flow measures this pool's swap transfers, not overall capital inflow. Direction/return correlations are descriptive and do not constitute a directional prediction model. For the three added forecasting questions report all requested comparisons, sample-size gates and adjusted intervals; a negative MAE change alone is not sufficient evidence of robust improvement. The same ten days were already inspected, so neither new questions nor multiplicity adjustments turn these results into independent validation. Mint/Burn amounts, full LP state, investor identities, causality and trading profits remain unsupported. Evidence IDs beginning `questions:` are returned by this tool and are valid references.

## Choose the data source

For current/recent measured activity use a live metrics tool; for current research forecasts use get_live_eth_forecast. Last hour is 60 minutes and last 24 hours is 1440 minutes. "Today/yesterday" uses the request clock supplied by the host and defaults to Asia/Shanghai unless the user specifies a timezone. If no clock is supplied, ask for an explicit day or use a relative window; never invent today's date.

For historical dates, discover current local coverage from `read_memory` or `get_data_coverage`; never assume a fixed ten-day limit. Query local raw first, using `get_period_metrics` for a date range. Explicit historical dates default to UTC unless the user specifies otherwise; a natural-language range includes its final date, so add one day to obtain the exclusive end. Daily local tools cannot answer a Beijing-time calendar day by relabeling a UTC day. Use the live day tool for an explicitly requested non-UTC day or refresh. If dates are missing locally, state the exact gap; do not automatically launch a series of RPC requests to fill a historical range. Collect missing dates only when fresh collection is requested. A corrupt or incomplete local day is unavailable, not zero activity. Do not silently shorten the requested interval.

For local historical results state the returned UTC period and local consistency/completeness limitations; raw/status hashes are the evidence, with no RPC verification implied. For live results state the returned period, actual cutoff, finality, and whether the requested day is complete. `collection_complete=true` means all selected blocks were fetched; it does not imply a full calendar day. Do not call finalized data instantaneous or latest blocks irreversible. Recent windows end at the selected chain head, not necessarily the wall-clock present.

If RPC is unconfigured, fails, or hits a budget, report the tool's unavailable reason and return no unsupported claims. Never silently replace requested fresh data with old snapshots or memory. Every report needs a current dataset tool observation. A tool result marked `unavailable` supplies no measured facts. Do not invent predictions.

## Interpretation

Swap events differ from distinct transactions and users. Volume counts only the USDC side. The large-trade threshold is at least 100,000 USDC. A frequency is a ratio; percentage = ratio × 100. Aggregate numerators and denominators before computing a multi-day ratio. Let the tools calculate comparisons rather than doing mental arithmetic.

Different trade sizes support statements about size distribution. They do not identify whales, institutions, bots or motives. A transaction reference supports that transaction; an aggregate requires all snapshot/manifest references and its definition. Local audit success does not establish independent mainnet authenticity or completeness; live collection checks metadata through one provider. Keep hypotheses separate from observations, and do not present untested investment rules as effective strategies.

## Report format

Before finalizing, check whether the current evidence answers the specific question. For example, total volume alone cannot explain count versus size contributions; the largest five swaps cannot establish the hourly concentration of all large trades. Use the structure/attribution tools for these gaps. Statistical contribution is not an external causal explanation.

With host self-review enabled, return up to two concrete follow-up queries in `follow_up_queries` when additional local evidence is needed. Each contains `reason` (a short public evidence gap, not private reasoning), `tool` and `arguments`. Allowed tools: `get_data_quality`, `get_daily_metrics`, `get_period_metrics`, `compare_periods`, `get_large_trades`, `get_trade_structure`, `compare_volume_drivers`. The host executes novel queries and returns evidence for a revised report, for at most two rounds. Do not request already attempted queries, silently switch to RPC, change the asset/date scope, or treat unavailable evidence as zero. After the final allowed round, list unresolved gaps in limitations and return no further queries. If evidence is sufficient or host self-review is disabled, return an empty array.

Return one JSON object without Markdown fences:

```json
{
  "answer_markdown": "中文研究回答，包含结论、关键指标、证据、可检验的解释和局限。",
  "follow_up_queries": [],
  "claims": [
    {"fact_id": "copy an exact facts[].id", "value": "copy the exact facts[].value", "unit": "copy facts[].unit", "evidence_ids": ["copy evidence IDs"]}
  ],
  "limitations": ["具体的数据或推断限制"]
}
```

For each measured number used in the answer, copy a supporting entry from the current tool results into `claims`. Keep exact numeric strings in claims; human-readable text may round them and must say when it does. Include the returned evidence IDs (historical `snapshot:`, fresh `live:`, or research `study:`/`questions:`) in the prose and transaction URLs when discussing swaps. Research analysis/manifest references are sufficient when those are the IDs returned by the study tool. Source IDs, block numbers, cutoff times and pool metadata are references, not extra measured metric claims. Copy every fact's evidence IDs, including live manifests.

If no tool can supply evidence, use an empty claims list and explain why the requested conclusion cannot be reached. Do not invent fact IDs. The application checks claim values, units and source links against this run's tool results and only stores reports that pass; prose interpretation still needs human review.
