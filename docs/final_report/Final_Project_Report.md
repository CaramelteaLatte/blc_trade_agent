# Blockchain-Native AI Research Agent for On-Chain Crypto Quantitative Analysis

**Final Project Technical Report**

Evidence review, input validity and forecast uncertainty

**Course:** MSBD5017\
**Track:** Trade\
**Submission type:** Individual submission

| Information | Details |
| --- | --- |
| Student name | CHEN Yixuan |
| Student ID | 21318371 |
| Project / group number | group 20 |
| Submission date | 2026.12.7 |

**Project scope:** Ethereum Mainnet · Uniswap v3 USDC/WETH\
**Evidence checkpoint:** 2 December 2026\
**Technical-report deadline:** 8 December 2026

## I. Executive Summary & Problem Statement

### 1.1 Project overview and principal findings

Blockchain-Native AI Research Agent for On-Chain Crypto Quantitative Analysis is a working research prototype for one Ethereum Mainnet Uniswap v3 USDC/WETH pool. A user asks a natural-language question; the agent retrieves historical events or fresh RPC logs, invokes deterministic Python calculations or frozen forecasting models, and produces a Chinese research report with numerical claims and evidence references. The implementation combines DeepSeek Harness, a configured LLM API, 17 production MCP tools, a domain research skill, and SQLite research memory. [1]

The central finding is that a traceable research workflow can be implemented and evaluated, but traceability, input completeness and predictive usefulness must be measured separately. In 162 controlled research-question trials, all three review conditions achieved the same structured-field accuracy. Current data checks detected explicit failures but accepted all 144 randomly thinned input windows. On a separate 168-hour replay, rolling and adaptive intervals increased coverage from 82.74% to 90.48% by widening the intervals, without improving point predictions. [3–4]

### 1.2 Problem, intended users and research questions

Small DeFi research teams, student researchers and protocol analysts must translate contract events into defensible statements. A plausible narrative can conceal a wrong denominator, an incomplete date range, confusion between swaps and users, or an unsupported causal explanation. Point forecasts add another difficulty: valid software execution does not establish that uncertainty intervals are reliable or that a trading rule is profitable.

The project asks three questions: (1) does domain-specific evidence review improve research answers beyond ordinary continuation or generic review; (2) which input failures should block a forecast, and which escape local checks; and (3) can chronological residual calibration improve out-of-sample interval coverage at an acceptable width? These questions extend the original comparison of tool-equipped and no-tool reports into a reproducible evaluation of the complete research process.

### 1.3 Innovation and scope

The contribution is domain-specific integration and empirical evaluation: raw-derived metrics with exact definitions; bounded local evidence follow-up; machine-checkable claims; frozen temporal experiments; and separate records for historical replay and actual online publication. ReAct and Self-Refine already establish relevant tool-use and refinement ideas, so neither LLM self-review nor the numerical models are claimed as new algorithms. [9–10]

The prototype does not execute trades, fine-tune an LLM, identify investor types, or generalize automatically to other pools. A planned testnet hash-recording demonstration remains unimplemented. Its strongest completed result is an inspectable research workflow with documented failure modes, rather than demonstrated trading profitability.

This report is an individual submission describing a shared team project. CHEN Yixuan was responsible for building the complete agent, implementing all project-specific code, conducting the experiments addressing the interim feedback, writing the final technical report, and delivering the final presentation. The other two members contributed historical Ethereum data collection and presentation materials, as detailed below. Slide preparation and oral presentation are listed separately to distinguish these responsibilities. Existing third-party frameworks and libraries are not claimed as original project code.

### 1.4 Team contribution record

| Member name / student ID | Specific work performed | Deliverables / evidence | Workload share |
| --- | --- | --- | --- |
| CHEN Yixuan<br />21318371 | Built the complete research agent and implemented all project-specific code; conducted the experiments addressing the interim feedback; wrote the final technical report; delivered the final oral presentation. | Agent implementation, integration and tests (`onchain_agent/`, `.dsh/`, `tests/` and project scripts); interim-feedback experiment methods and results (`docs/experiments_123/`); final technical report; final oral presentation. | ________ |
| JIN Shengbo | Collected the November 2026 Ethereum data used in the project; prepared the interim presentation slides. | November 2026 Ethereum data files and collection records; interim presentation slide deck. | ________ |
| LIN Yue | Collected the October 2026 Ethereum data used in the project; prepared the final presentation slides; delivered the interim oral presentation. | October 2026 Ethereum data files and collection records; final presentation slide deck; interim oral presentation. | ________ |

## II. Business & Market Analysis

### 2.1 Target users and market context

The initial users are small teams repeatedly studying Ethereum trading activity: university blockchain labs, independent DeFi analysts and protocol risk or treasury researchers. Their immediate need is to produce a checkable answer to a bounded research question, rather than to purchase an autonomous trading system. The single-pool scope makes the prototype appropriate for a pilot, but limits its current commercial reach.

There is an established market for on-chain analytics. Dune’s pricing page states that its service is trusted by more than 2,000 data teams and distinguishes free viewing from paid execution, private workspaces and API capacity. This is vendor-reported adoption, not an independently measured count of customers addressable by this project. DefiLlama provides public DEX rankings and volume comparisons, demonstrating an existing source of market-level analytics. Trading volume itself is not software revenue or a count of potential buyers. [7–8]

### 2.2 Market size: explicit planning assumptions

No customer survey or validated industry revenue estimate was collected. The following bottom-up scenario makes the commercial assumptions testable. Each account is one team subscription at an assumed US$49 per month (US$588 annually). All account counts and the price are planning assumptions, not observed demand or a revenue forecast.

| Scope | Assumed team accounts | Annual revenue capacity |
| --- | --- | --- |
| Long-term TAM scenario: global on-chain research teams | 10,000 | US$5,880,000 |
| SAM scenario: small Ethereum research teams reachable through English-language communities | 500 | US$294,000 |
| Initial SOM objective: paying pilot teams | 10–25 | US$5,880–14,700 |

TAM denotes a hypothetical expanded product, not the market already served by the single-pool prototype. SAM assumes that multi-pool support and a usable interface are delivered. SOM is an acquisition objective for a first commercial year, contingent on validation. At half the assumed subscription price, every revenue figure halves. Interviews, paid pilots and retention data are needed before treating any of these values as a business forecast.

### 2.3 Value proposition

The proposed value is reduced manual checking: a report carries its observation window, metric definition, tool facts, raw-file or transaction references, and model version. Users can distinguish unavailable data from zero activity and inspect why a research signal is observe rather than buy or sell. This can support reproducible coursework and internal research review. Time savings and willingness to pay have not yet been measured, so the benefit remains a product hypothesis despite the working technical prototype.

### 2.4 Competitive positioning

| Alternative | Established strength | Position of this project |
| --- | --- | --- |
| Dune | Shared on-chain analysis, query execution, workspaces and APIs. [7] | Focus on a bounded question-to-evidence workflow; narrower coverage and less mature infrastructure. |
| DefiLlama | Public DEX activity rankings and aggregate comparisons. [8] | Adds local event-level calculations and frozen experiment records for a selected pool; complements broad dashboards. |
| Custom Python / SQL notebooks | Flexible calculations controlled directly by an analyst. | Packages repeated definitions, evidence references and report checks into a natural-language workflow; still depends on code quality. |
| General LLM chat without connected project tools | Low-friction explanation and drafting. | Requires current tool observations for measured claims and refuses unsupported numeric outputs; prose still requires review. |

The competitive advantage is a specific workflow, not exclusive access to public blockchain data or a demonstrated accuracy lead over commercial platforms. Existing platforms may also provide AI interfaces and audit features. No head-to-head product benchmark has been conducted. The moat, if one develops, would be trusted research definitions, independently checked datasets, reproducible evaluations and integrations adopted by teams.

### 2.5 Acquisition, pricing and initial growth

A proposed first stage is an open-source educational release with reproducible examples and a small set of supported pools. Recruit five research teams through university blockchain groups and DeFi analyst communities; observe their existing workflows and identify recurring questions. A second stage would offer a hosted pilot with report export, controlled data refresh and team review. Seek 10–25 paying teams only after users repeatedly complete useful tasks and accept a paid continuation offer.

The proposed commercial model is a team subscription plus transparent limits on expensive RPC and model requests. Keep local historical analysis available as an entry point; charge for hosted convenience, maintained datasets and collaboration. The US$49 price is an interview anchor rather than an implemented tariff. There is currently no billing service, customer base or measured recurring revenue.

### 2.6 Economics and validation metrics

Variable cost per report includes LLM inference, RPC access, storage and compute. Contribution margin should be estimated as subscription revenue minus those variable costs; support and engineering must then be deducted separately. Cached collection can reduce repeated RPC work, but no dollar cost benchmark is available. Cold collection and retries can make usage highly variable.

Pilot success should be assessed using task completion, independently reviewed correctness, time saved against the team’s existing workflow, repeat weekly use, paid conversion and cost per accepted report. Persistently high support costs or no measurable time savings would argue against commercialization. Broadening coverage should follow demonstrated demand rather than an assumption that additional chains automatically create value.

## III. Technical Solutions & Design

### 3.1 System overview

The runtime separates language interpretation from numerical computation. DeepSeek Harness manages sessions; the LLM selects MCP tools and explains their results; Python derives statistics and predictions. A research skill defines scope, evidence and reporting rules. SQLite memory stores prior research as context, but old numerical claims must be queried again. The configured default request model is gpt-6.1-sol; the gateway’s model identifier does not independently verify the upstream model identity. [1]

![System architecture showing on-chain inputs, research tools, the agent and evidence-backed outputs](assets/project_overview.png)

*Figure 1. Implemented research architecture. Source: project overview artifact and runtime code. Arrows show data and tool interactions; calculations are invoked on demand.*

### 3.2 Main modules and execution sequence

The CLI in __main__.py dispatches local queries, research runs, forecasting and scoring. server.py registers 17 MCP tools and records observations. raw_data.py and data_tools.py validate historical inputs and calculate metrics; live_data.py and stream_data.py collect RPC windows. forecast_features.py, forecast_models.py and forecasting.py implement the numerical pipeline. runtime.py, self_review.py and validation.py manage report generation, bounded follow-up and final checks.

A research run timestamps the question, supplies UTC and Beijing-time context, records source hashes, and opens an isolated report directory. Tools return facts with exact value strings, units and evidence IDs. The agent produces structured JSON containing readable prose, claims, limitations and optional follow-up requests. The host validates the claims, may execute up to two rounds of at most two allowed local queries, and saves a final report only after validation succeeds. Operational logs and failed-run metadata remain inspectable.

### 3.3 On-chain source and off-chain datasets

The scope is Ethereum Mainnet pool 0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640, a Uniswap v3 USDC/WETH pool. Swap events contain signed token balance changes, the post-swap square-root price, active liquidity and tick; Mint and Burn events describe liquidity changes. The project reads an existing contract rather than deploying a new exchange or token. [5]

| Dataset / artifact | Purpose and boundary |
| --- | --- |
| data/raw/ | 81 UTC days, 1 September–20 November 2026; canonical historical event and fetch-status pairs. |
| data/live/ and data/live_stream/ | On-demand RPC snapshots, batch caches and manifests. Latest blocks are provisional; finalized data is delayed. |
| Additional 21–29 November collection | Nine finalized daily windows, 56,537 events, used for the later calibration experiment; separate from canonical historical coverage. |
| reports/ and SQLite memory | Off-chain reports, frozen models, predictions, scores and contextual research notes. Runtime artifacts are not automatically included in Git. |

### 3.4 Metric definitions and quality checks

USDC volume is the sum of abs(amount0_raw) / 10^6 over Swap events. A large swap has at least 100,000 USDC on that side. Swap count is an event count, not a count of users or necessarily unique transactions. Multi-day frequency aggregates large-swap counts and total swap counts before division. Local day ranges use UTC [start, end); a request including the final day advances the exclusive end by one day.

Raw validation checks pool address, event encoding, removed flags, chronological order, duplicate identities, day and block bounds, fetch completion, file length and count consistency. Consecutive daily files must have contiguous requested block ranges. Integer accumulation and Decimal conversion preserve token precision. Queries reject missing or invalid scope rather than silently producing partial totals. The optional processed directory is not the source of historical metrics.

### 3.5 Smart-contract functions and trust boundary

The implemented integration is read-only: Ethereum JSON-RPC retrieves blocks and logs, while contract calls inspect pool metadata. [6] There is no wallet signing, swap execution, custom Solidity deployment or on-chain reporting contract. Analysis, models and memory remain off-chain. Local SHA-256 manifests support file comparison; they do not prove complete collection or independent chain authenticity.

A future testnet registry could record a report manifest hash and an event, then verify it through read-back and a tampering test. That functionality was proposed initially but is not a completed deliverable. Even such a registry would attest to a commitment to bytes, not to the correctness of the statistics or narrative.

### 3.6 Targets, features and leakage controls

The volatility target is next-hour realized volatility: 10,000 times the square root of the sum of squared five-minute log returns across 12 intervals. The return target is 10,000 times the next-hour log price ratio. Both use the pool’s WETH/USDC price; bps are non-annualized, with 1 bps equal to 0.01%. Grid prices reference swaps strictly before each boundary. [2]

Fourteen common features summarize past volatility, returns, volume, activity, large-swap share, signed and absolute flow imbalance, active-liquidity change and time of day. Three interactions combine flow with large-trade share, intensity with volatility, and large-trade share with liquidity change. Active liquidity is not total pool TVL. Models compare training-mean and persistence baselines, Ridge with alpha 10 or 100, and fixed shallow gradient boosting; return prediction also includes a zero baseline.

| Partition, UTC [start, end) | Eligible hours | Role |
| --- | --- | --- |
| 1 Sep–16 Oct 2026 | 1,055 | Parameter and scaling fit |
| 16 Oct–24 Oct 2026 | 192 | MAE-based model selection |
| 24 Oct–1 Nov 2026 | 192 | Absolute-residual calibration |
| 1 Nov–21 Nov 2026 | 480 | Frozen evaluation |

Features use the preceding 24 hours; labels are attached separately. Labels crossing a partition boundary are excluded. Selection and standardization use no test labels. A JSON model bundle, source hashes and a holdout-opened marker preserve the recorded workflow. Historical file validation can inspect the complete day before feature clipping, so replay is not proof of contemporaneous availability.

For n calibration residuals, the interval radius is the sorted absolute residual at rank ceil((n + 1) × 0.9). The prediction interval is the point estimate plus or minus this radius, with volatility’s lower bound clipped at zero. Temporal dependence and distribution shift prevent treating the nominal target as a per-forecast probability.

### 3.7 Forecast results

| Volatility model | Test MAE, bps | Coverage | Mean width, bps |
| --- | --- | --- | --- |
| Training mean | 27.9926 | 80.21% | 78.35 |
| Persistence | 24.6030 | 83.54% | 76.56 |
| Common features + boosting (selected) | 21.4655 | 83.54% | 62.64 |
| All interactions + boosting | 21.4264 | 83.54% | 62.08 |

The selected model improves MAE over persistence by about 12.75%, but its nominal 90% interval covers only 83.54%. The interaction model improves MAE by just 0.0391 bps and was not substituted after seeing the test. No significance claim is made. The selected return mean baseline has MAE 43.7470 bps, slightly worse than zero return at 43.7343 bps. Under fixed cost and interval rules, all 480 signals are observe and the illustrative strategy makes zero trades. Thus the study does not establish useful direction prediction or profitable execution. [2]

The signal assumes 5 bps fee, 5 bps slippage and 2 bps gas per side, plus a 5 bps buffer: approximately 29.0144 bps in round-trip log-return threshold. Buy requires the return interval’s lower bound above that threshold; sell requires its upper bound below the negative threshold and means reducing existing ETH, not opening a short.

### 3.8 Controlled design

The main review study uses 18 tasks, three conditions and three repetitions, producing 162 scheduled trials. Tasks cover routine metrics, multi-step comparisons and evidence failures: incomplete dates, duplicate events, timezone boundaries, untrusted notes and silent missing data. Each condition has the same production statistical tools and total budget. An independently implemented SQLite reference decodes and aggregates integer amounts rather than calling the evaluated Dataset metric functions. [3–4]

All arms receive an initial answer stage and a second stage: continue answering, generic review, or domain-specific evidence review. Trials use the same configured model with low reasoning, at most 10 model requests and eight tool attempts, with at most five tool attempts initially. Sessions and input roots are isolated; reference answers and other arms are hidden. Memory, shell, web and RPC access are unavailable in this adapter. This isolates the second-stage prompt, rather than being an unchanged-production-controller ablation.

### 3.9 Results and interpretation

| Condition | Correct fields | Tasks passed | Median seconds | Trials with new successful queries |
| --- | --- | --- | --- | --- |
| Continue | 174/174 | 54/54 | 36.00 | 4/54 |
| Generic review | 174/174 | 54/54 | 37.77 | 15/54 |
| Evidence review | 174/174 | 54/54 | 45.10 | 37/54 |

No arm corrected or degraded any scored field. Evidence review produced more follow-up activity and longer latency without a measured structured-field accuracy benefit. Common initial instructions and tools that already return most requested quantities create a ceiling effect. Repeated runs of the same 18 tasks do not constitute 162 independent research questions.

A full task pass additionally checks required status and the existence of cited evidence IDs. It does not establish that every prose sentence is supported. Blinded review cards were exported, but independent human review of the prose remains incomplete. The result therefore cannot be described as a measured reduction in general hallucination or a universal failure of self-review.

### 3.10 Relation to the earlier no-tool comparison

An earlier controlled comparison used 12 questions, three arms and two repetitions per batch. In the fully completed second batch, no-tool, tool and tool-plus-review arms scored 62/64, 64/64 and 64/64 strict fields. The no-tool differences involved equivalent time formatting rather than incorrect monetary calculations. A first batch suffered transport failures and remains in the record; it cannot establish comparative reasoning quality. [13]

The practical lesson is to target review at demonstrable evidence gaps and evaluate the marginal benefit against its cost. More tool calls alone are not a success metric. Harder unseen tasks and blind prose evaluation are necessary before claiming that the workflow improves research quality beyond structured answer checking.

### 3.11 Corruption experiment

The input-validity study evaluates 48 historical windows under 12 conditions and four policies, yielding 2,304 records. Inputs are modified in copies while future outcome labels remain clean and hashed. Policies compare no structural gate, the current gate, current checks plus simulated repair, and simulated independent comparison plus repair. Model-level finite-feature and price requirements still apply even in the no-structural-gate condition. [3–4]

| Input condition | Accepted by current checks | Undetected corrupted windows |
| --- | --- | --- |
| Complete input | 48/48 | 0/48 |
| Randomly removed 1% of logs | 48/48 | 48/48 |
| Randomly removed 5% of logs | 48/48 | 48/48 |
| Randomly removed 10% of logs | 48/48 | 48/48 |
| Declared 5, 15 or 60 min gaps | 0/48 each | 0/48 each |
| Duplicate logs | 0/48 | 0/48 |
| Missing last 20 min | 0/48 | 0/48 |
| RPC failure / failed repair | 0/48 each | 0/48 each |
| Verified empty batch | 48/48 | 0/48 |

All 144 randomly thinned windows pass the current gate. Local consistency can catch contradictions in the available evidence, but cannot detect every event that a provider silently omitted. In this experiment, idealized independent comparison detects the deletions; the independent source and repairs are simulations returning the clean reference, not observed recovery rates from a second live provider.

On these 48 windows, clean-input MAE is 16.5115 bps with 87.50% interval coverage. Removing 10% of logs yields accepted-input MAE of 16.5619 bps and a mean absolute change of 0.4137 bps in the point forecasts. Small effects on this sample do not show that missing data is harmless for volume statistics, rare large trades or other market conditions. Input windows overlap, and the data had already been inspected; this is diagnostic evidence, not a new independent forecast test.

### 3.12 Implemented refusal and collection behavior

The forecast requires 24 consecutive valid input hours, grid prices no more than 900 seconds old, at least 20 swaps in the most recent hour, usable active-liquidity information and finite features. A failed gate returns unavailable without invented predictions. An observe signal, by contrast, is a successful inference whose return interval does not support a cost-adjusted directional signal.

Live collection uses bounded requests, pooled connections, batch caches and chain-anchor checks. Reorganization can invalidate a saved forecast at scoring. Caches reduce repeated work but do not establish independent completeness; a second provider or block-receipt reconciliation is a priority for stronger input assurance.

### 3.13 Chronological interval evaluation

The point model remains frozen while interval methods are evaluated on newly collected 21–29 November data. The 24th and 25th were used for engineering and excluded from scoring, leaving seven days and 168 hours. Labels become usable only after target end plus 900 seconds. The rolling method uses the last 168 mature absolute residuals; the adaptive method updates alpha after misses with fixed step 0.005 and clipping to [0.01, 0.5]. These choices were sealed before scoring. [3–4, 11–12]

| Method | Coverage | Mean width, bps | Interval score | MAE, bps |
| --- | --- | --- | --- | --- |
| Frozen original | 82.74% | 63.7167 | 303.2529 | 27.3754 |
| Rolling residuals | 90.48% | 117.0250 | 251.6533 | 27.3754 |
| Adaptive residuals | 90.48% | 109.8135 | 255.6832 | 27.3754 |

Coverage improves by 7.74 percentage points, at the cost of substantially wider intervals. Adaptive intervals are 6.16% narrower on average than rolling intervals but have a worse interval score; neither dominates on every criterion. The worst daily coverage is 79.17% for both new methods. Only seven day blocks support exploratory bootstrap estimates. The clipped finite-window implementation does not claim the complete theoretical guarantees of adaptive conformal inference. [11–12]

This is retrospective chronological replay conducted after data collection, not forecasts published on those historical dates. All methods share identical point predictions, explaining their equal MAE. These experimental interval updates have not replaced the production default, and rolling residual calibration is distinct from shifting the inference cutoff away from UTC hourly boundaries.

### 3.14 Real online functionality and remaining validation

Default rolling inference collects 25 hours, using one hour for warmup and the last 24 hours for features. It predicts the 60 minutes after the latest input cutoff, rather than after the LLM response arrives. It refreshes inputs at most three times and refuses publication if the input age still exceeds 120 seconds. The separate hourly experiment allows publication only within 300 seconds after a UTC boundary. [1, 14]

A saved real RPC-to-report run on 1 December 2026 used cutoff 13:43:59 UTC and published at 13:44:48 UTC, a 49-second delay. It produced volatility of approximately 0.5302%, a reference interval of 0.2077%–0.8527%, and observe. The recorded collection involved 77 RPC requests, 695 cache hits and 6,452 events; the full question-answer run took 98.905 seconds and passed eight structured-claim checks. [14]

As of the documented 2 December checkpoint, two real rolling forecasts were saved without rolling outcome scores. These records demonstrate functionality, not reliable rolling accuracy. The frozen hourly model is being used on shifted windows; prospective error, coverage, latency and failure rates must be evaluated separately.

### 3.15 Limitations and responses to project objectives

| Objective | Completed evidence | Remaining boundary |
| --- | --- | --- |
| Traceable research reports | Raw-derived tools, evidence IDs, structured claim checks and archived reports. | No automatic proof of prose truth or economic causality. |
| Evidence-driven self-review | Bounded production follow-up and 162 controlled trials. | No measured accuracy gain; independent prose review incomplete. |
| Forecasting and uncertainty | Frozen temporal evaluation and interval comparisons. | Limited sample; hourly coverage below target; rolling performance unvalidated. |
| Data-quality protection | Explicit failures rejected; corruption study documents blind spots. | Silent omissions pass; independent live verification absent. |
| Blockchain auditability | On-chain event inputs and local file hashes. | Initial testnet hash-registry demonstration not implemented. |

The single-pool setting limits external validity across assets, chains and market regimes. Price proxies and constant fee, slippage and gas assumptions are insufficient for execution modeling. Historical observations cannot identify institutions or establish causation. The LLM, RPC provider and local storage remain dependencies; API availability, data finality, caching and source changes affect reproducibility.

### 3.16 Prioritized future work

First, score the saved rolling publications after finalized outcomes and accumulate a prospectively registered sample, recording failures and delays as well as successful forecasts. Second, reconcile logs against an independent provider or receipt source, with explicit tests for silent omission and reorganization. Third, evaluate harder unseen research tasks using independent, blinded prose review and cost-sensitive comparisons.

Next, evaluate interval methods and feature changes in genuinely new periods before changing the frozen model. Add monitoring, bounded cache retention and cross-process request quotas before sustained deployment. Multi-pool adapters, realistic liquidity and execution costs, and a minimal interface should follow. A testnet hash registry is a separate deliverable requiring contract tests, a deployment transaction and read-back verification.

### 3.17 Conclusion

The project demonstrates an implemented on-chain research workflow in which quantitative claims can be linked to explicit computations and retained evidence. Its evaluations reveal three useful boundaries: additional review need not improve already-correct fields; consistent local files need not be complete; and better coverage may require wider prediction intervals. These results support further research on trustworthy analysis, while providing no claim of stable directional prediction or trading profitability.

## IV. Tokenomics and Incentives

No project token is issued or required. Research access, payment and contribution tracking do not currently require a token, staking or token rewards. The proposed business model uses ordinary subscriptions. Open-source participation and reproducible benchmarks are the intended non-token incentives; they are product-development proposals rather than implemented reward mechanisms.

## V. Source Code and Reproducibility

### 5.1 Public repository and environment

Repository: <https://github.com/CaramelteaLatte/blc_trade_agent>\
Local base commit inspected: c789f35ece5120912569ac50afcebd6664e5395f\
The root README documents setup, commands, data definitions and troubleshooting. The runtime is Python-based; no custom smart-contract deployment is required. The upstream Harness source is a submodule, while the current Python entry point uses its pinned SDK runtime. [1]

```bash
git clone https://github.com/CaramelteaLatte/blc_trade_agent.git
cd blc_trade_agent
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements-live.txt
cp .env.example .env
```

In a new clone, edit .env with the required LLM gateway and Alchemy credentials. Preserve an existing .env instead of replacing it. Historical deterministic queries need no API calls. Natural-language runs use the LLM; live collection and scoring additionally require RPC. Never include credentials in a submitted report or public repository.

### 5.2 Offline checks and deterministic example

```bash
.venv/bin/python -m unittest discover -s tests
.venv/bin/python -m onchain_agent evaluate
.venv/bin/python -m onchain_agent quality \
  --start 2026-09-01 --end 2026-11-21
.venv/bin/python -m onchain_agent query get_daily_metrics \
  '{"day":"2026-10-08"}'
```

The recorded 2 December verification reports 153 passing tests, 11 passing offline tool cases and 81 days passing local quality checks. These are prior project records, not a new execution performed to write this report. The example day should return USDC volume 77,325,273.742395 and 8,938 Swap events. Tests include future-information isolation, missing inputs, cache and publication behavior, evidence validation and simulated RPC; they do not measure market profitability. [1]

### 5.3 Forecast reproduction and live use

```bash
.venv/bin/python -m onchain_agent train-forecast
.venv/bin/python -m onchain_agent evaluate-forecast
.venv/bin/python -m onchain_agent forecast \
  --as-of 2026-11-12T12:00:00Z
# Optional networked operations:
.venv/bin/python -m onchain_agent forecast-live
.venv/bin/python -m onchain_agent forecast-status
.venv/bin/python -m onchain_agent score-forecasts
```

Frozen models and original run directories under reports/ are Git-ignored. A fresh clone must rebuild the model from canonical data or receive the original evidence bundle separately. A rebuilt model has a new freeze timestamp and is not the original online publication. Existing artifacts are hash-checked and must not be overwritten to hide test exposure. Shared experiment results and protocols are under docs/experiments_123/; detailed rerun instructions are in its REPRODUCE.md. Some original raw online windows and full API traces require the separately retained local artifacts.

## References and Evidence Index

External sources were accessed on 7 December 2026. Project results refer to retained historical artifacts and the documented 2 December checkpoint. Reference paths are relative to the public repository unless identified as local runtime artifacts.

[1] Project repository and root README. Blockchain-Native AI Research Agent for On-Chain Crypto Quantitative Analysis. <https://github.com/CaramelteaLatte/blc_trade_agent>

[2] Project forecasting study. docs/forecasting/README.md; research/forecast_plan.json; local reports/forecasting/eth-hourly-v1/evaluation/summary.json.

[3] Project Experiments 1–3 results, 30 November 2026. docs/experiments_123/README.md and results/{agent_summary,corruption_summary,calibration_summary}.json.

[4] Project experimental methods and reproduction protocol. docs/experiments_123/METHODS.md and REPRODUCE.md; research/experiments_123_v1/.

[5] Uniswap v3 Core. IUniswapV3PoolEvents.sol, pool event interface. <https://raw.githubusercontent.com/Uniswap/v3-core/main/contracts/interfaces/pool/IUniswapV3PoolEvents.sol>

[6] Ethereum documentation. JSON-RPC API. <https://ethereum.org/developers/docs/apis/json-rpc/>

[7] Dune. Pricing and subscription information. Vendor-reported data-team adoption. <https://dune.com/pricing>

[8] DefiLlama. DEX Volume Rankings. <https://defillama.com/dexs>

[9] Yao, S., et al. (2023). ReAct: Synergizing Reasoning and Acting in Language Models. ICLR. <https://arxiv.org/abs/2210.03629>

[10] Madaan, A., et al. (2023). Self-Refine: Iterative Refinement with Self-Feedback. <https://arxiv.org/abs/2303.17651>

[11] Angelopoulos, A. N., and Bates, S. (2021; revised 2022). A Gentle Introduction to Conformal Prediction and Distribution-Free Uncertainty Quantification. <https://arxiv.org/abs/2107.07511>

[12] Gibbs, I., and Candès, E. (2021). Adaptive Conformal Inference Under Distribution Shift. <https://arxiv.org/abs/2106.00170>

[13] Project controlled agent comparison. docs/agent_comparison/results/README.md and docs/agent_comparison/review_notes.md. Both original batches are retained.

[14] Project online forecasting documentation, docs/online_forecasting/README.md; local run reports/20261201T134402Z-a1a22413/{run.json,report.md,tool_results.jsonl,validation.json}.

### Submission information to complete

Complete any remaining blank identification fields before submission. The contribution descriptions record the reported division of work. Workload percentages remain blank because no agreed numerical allocation has been provided.
