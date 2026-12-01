# Blockchain-Native AI Research Agent for On-Chain Crypto Quantitative Analysis

本项目面向 MSBD5017 的 Trade Topic 2：构建一个能够查询链上数据、计算量化指标、识别市场现象，并生成有证据支持的研究结论与策略假设的 AI research agent。

**已完成历史分析、自检追问、预测区间、ETH 研究信号，以及接入 RPC 的有界整点监测原型。** 研究 Agent 使用 DeepSeek Harness + LLM API，默认连接 `https://sing.hku.icu/v1`，请求模型 `gpt-6.1-sol`。支持研究记忆、交易证据和报告数值核验。预测由 Python 数值模型完成，LLM 负责调用与解释，没有微调 GPT。实时管线的功能测试与真实市场效果分开验证，目前不能证明可靠方向或交易盈利；长期连续服务仍待验收。Codex 订阅入口保留为可选后端。更新日期：2026-11-30（北京时间）。团队成员见 [proposal.md](proposal.md)。

**历史指标直接从 raw 计算，不依赖 `data/processed/`。** 当前程序读取的 `data/raw/` 已覆盖 **2026-09-01 至 11-20，共 81 天**，通过本地一致性检查。新增文件原来位于 `data/raw_data/` 和 `data/`，已校验后复制导入，原文件保留；10 月重复副本不重复计数。本轮另从 RPC 采集了 11 月 21–29 日的实验日窗口，保存在 `data/live_stream/`，没有合并进 `data/raw/` 或旧训练分区。原十天探索性研究单独保留；新增 `eth-hourly-v1` 使用 9—10 月训练、验证和校准，11 月 1—20 日测试，不覆盖旧实验。

## 运行修复：实时预测失败时的状态说明（2026-12-01）

**本次上传包含尚待真实端到端验收的滚动预测模式。** `get_live_eth_forecast()` 和 `forecast-live` 现在默认使用 `rolling`：以最新链上时间为输入截止，预测其后 60 分钟，输入过旧时有限次补采，不要求在整点后五分钟内提问。返回预测、参考区间、研究信号、近期市场指标及实际输入覆盖/质量。它复用冻结的整点模型，**滚动时段的准确率和区间覆盖率尚未独立验证**，不能沿用整点评测成绩作保证。

原整点实验保留为 `--mode hourly` / 工具参数 `mode="hourly"`。`forecast-status`、`score-forecasts` 也默认读取滚动记录；查询原整点记录时必须加 `--mode hourly`。两种模式分开保存，`watch-forecasts` 仍是原整点调度。上传前全套 **153 项测试通过**，包括滚动模式专项离线测试；本次按用户要求先上传，尚未运行新的真实 RPC + LLM 完整验收。下面的真实采集复测记录属于此前的整点模式。

修复 `get_live_eth_forecast` 在 Harness 子进程中遇到的 IPv6 代理绕过列表兼容问题：Harness 自动加入的 `[::1]` 会使当前 HTTPX 在发起 RPC 前报 `InvalidURL: Invalid port: ':1]'`。现在 Python 客户端将它规范为 `::1`，保留代理路由设置；工具意外失败也会保存脱敏后的错误类型、原因，并显示终端进度。

另修复 `Self-review draft numerical validation failed: Data was retrieved, but the report has no structured numerical claims.` 的一个误拦场景：当前预测明确失败/等待发布，而唯一可用数值只是旧在线记录的计数时，允许报告仅说明状态、不填写预测数值。有效预测、交易指标及主动引用的计数仍须核验，失败不会被改成“观望”或伪造成功。详见[在线预测排错说明](docs/online_forecasting/README.md#实时查询的错误与状态)。

## 最新交付：三项研究实验完整结果（2026-11-30）

已完成 **真实研究题自检对照、缺失数据影响、滚动/自适应区间校准**。实际运行、独立数值参考、输入/代码封存、原始证据、逐次评分及七组英文 PNG/PDF 均已保存。**136 项测试通过，最终完整性审计通过。**

| 实验 | 执行规模 | 实际结论 |
| --- | --- | --- |
| 1. 自检是否有额外收益 | 18 道完整日研究题 × 继续作答/通用自检/证据自检 × 3 次重复，共 162 个真实问答试次，全部完成 | 三组均 174/174 字段正确、54/54 结构化完整任务通过；自检没有额外字段准确率收益。证据自检中位耗时 45.10 秒，继续作答 36.00 秒；正文独立人工审阅仍待完成 |
| 2. 数据不完整时能否预测 | 48 个固定历史窗口 × 12 种输入条件 × 4 种检查/恢复政策，共 2,304 条结果 | 当前检查能拦住已知缺口、重复与过旧价格；随机漏 1%/5%/10% 的 144 个窗口全部漏检。补采与独立来源比较是明确标注的模拟，不能当成真实核验成功率 |
| 3. 新日期区间校准 | 新采集 9 日、56,537 条事件，6,012 次 RPC 调用；排除已联调的 11 月 24、25 日后评分 168 小时 | 原区间覆盖 82.74%，滚动/自适应均 90.48%；平均宽度从 63.72 bps 增到 117.03/109.81 bps。自适应更窄但 interval score 略差，最差日覆盖仍只有 79.17% |

第三项是**按时间顺序的历史回放**，使用到期后才可见的标签，保持点预测模型不变；三组点预测 MAE 均为 27.3754 bps。不能将区间覆盖改善写成点预测更准、已经实现长期实时可靠预测或盈利。本轮没有替换生产默认区间；历史原模型与旧评测的封存哈希仍一致。

**[三项实验总结、图表和结论](docs/experiments_123/README.md)** · [完整方法与限制](docs/experiments_123/METHODS.md) · [复现命令](docs/experiments_123/REPRODUCE.md) · [逐次结果与审计](docs/experiments_123/results/integrity.json)。可以直接使用图表和真实结论制作 PPT，不能把“有效引用 ID”当作自然语言全文已核验。

## 上一轮交付：三组 Agent 受控评测与英文图表（2026-11-26）

已实现 **12 题 → 独立 SQLite 参考 → 冻结题目与评分 → 无工具/工具/工具加自检 → 逐次证据与开销 → 两张英文图**。每批 72 次真实 GPT‑6.1 Sol 尝试；第一批 36 次传输失败全部保留，恢复连通后完整复跑，第二批 **72/72 成功**。当前 **126 项测试通过**。

**这次具体跑了什么？** 让同一个模型回答交易分析题，对比 A 直接根据给定数据回答、B 使用计算工具、C 使用工具并额外自检。输入来自已有 raw 数据中的 2026-10-04、10-08、10-09 三天，分别选取 18、26、18 条 Swap，共 62 条刻意选取的样本，不代表三天的完整交易。每题三组看到相同的数据。

| 题型（每类 3 题） | 测试内容 |
| --- | --- |
| 基础查询 | 单笔 USDC 金额；Swap、独立交易和用户数的区别；最大三笔交易 |
| 指标计算 | 总成交额与均额；合并样本的大额占比；ETH 买入、卖出及净买入金额 |
| 研究分析 | 成交额变化的笔数/均额贡献；大额交易的小时集中度；身份、因果与未来收益的证据是否足够 |
| 数据异常 | 在测试副本中注入缺组、采集未完成、重复日志，检查能否识别问题并拒绝报告完整统计 |

**2026-11-27 补跑：** 按用户要求，第一批 36 个连接失败项另行重跑，**36/36 调用成功、97/97 个回答字段通过**；6 次因状态标签不一致未获完整任务通过。见 [失败项补跑记录](docs/agent_comparison/retries/20261127/README.md)。原始记录与下表分数保持不变。

**97/97 的含义：** 36 次补跑合计有 97 个要求核对的答案字段，包括金额、计数、比例、标识及应明确未知的字段，它们均与独立参考一致。一份答案可能包含多个字段；回答状态与解释边界另行评分。这项指标衡量分析问答的字段正确性，ETH 预测能力由 [单独的预测实验](docs/forecasting/README.md) 评估。本次问答评测读取固定历史样本，没有新增模型训练。

| 第二批条件 | 严格字段评分 | 中位耗时 | 可以怎样解释 |
| --- | --- | --- | --- |
| A：无工具 | 62/64 | 13.17 秒 | 两处扣分只是等价 UTC 时间字符串格式，不能说成交易金额算错 |
| B：计算工具 | 64/64 | 19.45 秒 | 样本内字段均与独立参考相符 |
| C：工具＋额外自检 | 64/64 | 28.93 秒 | 24 对初稿/最终稿评分未变、宿主补查 0 次；未观察到额外准确率收益 |

三组各自 6 次故障题均正确拒绝；正文尚待独立人工审阅。小样本、明确公式与首次答题已有充分证据限制了实验难度，不能据此宣称工具/自检普遍提升、预测准确或交易盈利。C 使用只读样本适配器，不是未修改的完整生产自检模块。

**[评测 README、方法、命令与两张 PPT 图](docs/agent_comparison/README.md)** · [两批全部结果](docs/agent_comparison/results/README.md) · [格式、状态与网络失败诊断](docs/agent_comparison/review_notes.md)。图表、CSV 和审阅卡已放入可分享的 `docs/agent_comparison/results/`，不依赖被 Git 忽略的本地运行目录。

## 已交付：RPC 输入、前瞻记录与到期评分（2026-11-25）

新增 **限速/连接复用 → 批次缓存与续传 → 25h 输入检查 → 冻结模型 → 及时发布 → finalized 到期评分**。当前共 **17 个 MCP 工具**。在线窗口与历史快照的特征一致性已测试；没有重训模型或改写 11 月历史测试。

真实采集完成 UTC `[11-24 07:00, 11-25 08:00)` 的 **6,493 条事件**，复用 163 批、612 次请求、约 319 秒；同窗全缓存复用约 **21 秒**。最初实测出现 HTTP 429，已加入每客户端最多 2 次请求/秒和共享退避，成功这一轮没有再出现 HTTP 429。最新 **120 项测试、11 道离线工具题通过**。

**[在线监测 README：命令、时间口径、证据与限制](docs/online_forecasting/README.md)**。UTC 08:10 的运行已经错过发布窗口，因此没有倒填预测。UTC 08:12 启动有限监测：下一次 UTC 09:00（北京时间 17:00）尝试发布，等目标结束且 finalized 后评分，首个真实评分后停，设置 145 分钟调度窗口。最新状态请读取 [任务记录（本机）](reports/online_forecasts/monitor/run.json) 或执行下方命令；这段文字记录启动情况，不预先宣称真实评分已完成。

```bash
# 只看已保存的前瞻预测与评分，不调用 RPC
.venv/bin/python -m onchain_agent forecast-status

# 自己启动有限监测；当前已有任务时不要重复启动
.venv/bin/python -m onchain_agent watch-forecasts --duration-minutes 145 --stop-after-scores 1
```

新环境需安装 `requirements-live.txt`。模型目标仍是整点后的一小时，实际发布最多延迟五分钟且必须早于目标结束；`as_of` 与 `issued_at` 分别记录。`waiting_for_boundary`、不可用、观望和待评分是不同状态。功能闭环的快速测试采用模拟时钟/RPC并明确标注，不能替代真实市场验证。上述新工程进展不改变下文原中期报告的阶段性表述。

## 已交付：冻结预测、区间与 ETH 研究信号（2026-11-25）

已完成 **81 天数据 → 时间切分 → 基线/Ridge/提升树 → 组合特征与消融 → 残差区间 → 480 小时测试 → Agent 历史回放**。模型、数据来源、参数、评分和代码哈希均保存。该阶段新增 `get_eth_forecast` 与 `get_forecast_study`，工具数当时为 15。

| 本轮结果 | 可以得出的结论 |
| --- | --- |
| 波动率主模型 MAE **21.4655 bps**，持续性基线 **24.6030 bps** | 这一个测试时段的点预测误差有所降低 |
| 组合特征 MAE **21.4264 bps**，额外差异很小 | 已做消融；尚不能宣称组合特征稳定有效，也不据测试成绩换主模型 |
| 目标 90% 的区间：波动率实际 **83.54%**，收益实际 **83.96%** | 区间存在覆盖不足，90% 不能当成成功概率 |
| **480 次观望、0 笔交易** | 收益模型与固定成本规则没有支持交易；不包装成盈利结果 |

**[完整方法、结果、命令与 PPT 图表](docs/forecasting/README.md)** · [四页英文图表 PDF（本机）](reports/forecasting/eth-hourly-v1/presentation/forecast_results.pdf)。真实 GPT‑6.1 Sol 运行用时 **176.361 秒**，自动补查输入质量，**17 条结构化数值核验通过**。该阶段 **104 项测试、11 道离线工具题通过**。

```bash
# 使用已经冻结的模型回放；不调用 LLM 或 RPC
.venv/bin/python -m onchain_agent forecast --as-of 2026-11-12T12:00:00Z

# 通过 Agent 解释预测和区间
.venv/bin/python -m onchain_agent run --no-memory '只使用本地冻结模型：回放2026-11-12 12:00 UTC，说明下一小时波动率、收益区间与ETH买入/卖出/观望研究信号，解释依据和限制。不要调用RPC。'
```

新环境先安装 `requirements-forecast.txt`，执行 `train-forecast`、`evaluate-forecast`，完整步骤见上方文档。历史回放 `as_of` 必须带时区且为整点，不早于模型校准截止；缺本地输入时返回 `unavailable`。新在线入口单独从 RPC 采集，仍不以历史结果冒充现在。11 月测试已打开，后续改进需要另留评估时间段。

## 已交付：交易结构分析与自检追问（2026-11-25）

已完成 **81 天数据接入 → 交易结构工具 → 初稿检查证据缺口 → 自动补查 → 修订并核验**。新增 `get_trade_structure`、`compare_volume_drivers` 和 MCP 质量工具；宿主自检最多两轮，每轮两项本地查询，重复请求跳过，初稿数值错误则停止。2026-11-26 新增 [三组受控样本评测](docs/agent_comparison/README.md)；完整生产流程、多题解释质量的独立人工评测仍待完成。

一次真实 GPT‑6.1 Sol 运行识别了“缺贡献分解”和“缺大额小时结构”两个缺口，补查后 **26 条结构化数值核验通过**，耗时 **128.711 秒**，没有调用 RPC。该阶段 **92 项测试和 11 道离线工具题通过**；随后已完成上方新增预测实验。

**[使用说明、真实运行与英文 PPT 图表](docs/research_review/README.md)** 包含初稿/最终报告、自检记录、数据导入清单及图表下载链接。

```bash
# 自然语言分析，默认启用自检；--no-memory 用于隔离演示的旧笔记
.venv/bin/python -m onchain_agent run --no-memory '只使用本地raw：为什么2026-10-08的成交额高于10月4日？10月8日的大额交易是否集中在几个小时？日期按UTC，说明证据和局限。'

# 不调用 LLM/RPC，生成两张英文 PPT 图及证据表
.venv/bin/python -m onchain_agent.structure_charts --a-day 2026-10-04 --b-day 2026-10-08
```

使用 `run --no-self-review` 可关闭宿主补查作对照。后续新增数据可运行 `import-raw <目录>`，校验后复制到 `data/raw/`；相同副本跳过、冲突不覆盖。所有自然日与 `end` 不包含的口径保持不变。

## 最新需求与实施安排（2026-11-23）

团队确认先研究 **ETH 的买入/卖出/观望**，沿用现有 USDC/WETH 池；不扩展股票或多币种选币。还要回答“成交额为什么上升”“大额交易是否集中在某些小时”“缺数据时预测是否可用”。老师未明确要求现场展示或最终截止时间，成果以 **PPT 图表、保存的问答与证据、可复现命令**为主。

完整需求、队友数据交付格式、时间切分、逐阶段验收和 PPT 六页安排见 **[下一阶段实施计划](docs/next_phase_plan.md)**。实施顺序为：**数据质量 → 交易结构工具与自检追问 → 组合特征和波动率预测区间 → ETH 收益预测与扣费信号评估 → 新数据接入和展示材料**。前四项已有历史原型及结果；波动率本身不能提供涨跌方向，收益目标单独训练评估。

**早期质量诊断阶段记录：** 历史指标与 RPC 工具返回 `data_quality`，说明缺日、缺采集状态、无效数据及建议动作。RPC 失败保留已完成和仍未确认的请求区块范围；没有交易的成功请求不算漏采。该阶段 **79 项测试、8 道离线工具题通过**，当时没有新训练模型或真实 API 调用；最新预测及验收结果以上方交付为准。程序仍未自动补采月份。

```bash
# 离线检查现有 31 天 raw，end 不包含；不调用 LLM 或 RPC
.venv/bin/python -m onchain_agent quality --start 2026-10-01 --end 2026-11-01
```

`forecast_use=blocked` 表示本次输入不能用于预测；`not_assessed` 表示还未通过具体模型的特征窗口、新鲜度及校准检查，不能理解为可交易或高置信度。本轮质量检查不取代独立链上核验，完整实时系统仍按下文列为后续目标。

## 中期报告口径与下一阶段计划

**中期报告不将“实时数据分析”或“实时预测”列为已经完成的成果。** 统一围绕“历史研究流程已完成，实时分析与预测将在下一阶段实现”展开。本文保留已有 RPC 原型的内部联调记录，以便后续开发使用；这些局部验证不等于已经交付持续运行的实时系统，也不作为中期展示的完成项。

### 中期展示的已完成工作

| 展示内容 | 可以报告的成果 | 需要说明的范围 |
| --- | --- | --- |
| 基于 DeepSeek Harness 的研究 Agent | 接通 LLM API、专用 skill、MCP 研究工具与研究记忆 | 属于 Harness 的领域化扩展，上游核心源码未修改 |
| 历史数据分析 | 对单个 Ethereum Uniswap v3 池的十天原始事件进行审计、解码，分析成交量、交易规模、方向与波动 | 范围为 2026-10-01 至 10-10 UTC，不代表实时市场状态 |
| 历史数据上的预测实验 | 拟合统计基线与 OLS 模型，用前六天训练、后四天测试，比较链上信号对下一小时波动率的增量价值 | 有效训练 142 小时、测试 96 小时；数据已经用于探索，尚无全新独立样本验证 |
| 研究报告与证据核验 | Agent 调用计算工具并生成报告，保存数值引用、计算规则、输入与产物哈希 | 核验结构化数值与引用；正文解释和因果判断仍需审阅 |

中期的 innovation 聚焦于**有证据约束的 Harness 领域扩展，以及可复现的历史分析与预测研究流程**。LLM 负责问题理解、工具选择和解释，确定性程序负责计算与模型评估。LightGBM、Transformer、持续采集、在线预测和到期自动评分均属于后续计划，不写成已完成成果。

可直接用于中期报告的描述：

> 本阶段，我们基于 DeepSeek Harness 构建了面向链上量化研究的 AI Agent，完成历史数据查询、指标分析、预测实验及研究报告生成流程。系统使用 Ethereum 上 Uniswap v3 交易池的历史事件，分析成交量、买卖方向和大额交易集中度，并通过统计模型研究这些特征对下一小时波动率的预测价值。实验采用按时间划分的训练与测试数据，将预测结果与简单基线比较，报告误差、不确定性和研究局限。通过专用工具、研究记忆、数值核验和证据记录，分析过程能够被追溯和复算。
>
> 下一阶段，我们将重点实现实时数据分析与预测，连接持续链上采集、增量特征计算和已训练模型推理，使 Agent 能够基于最新可用数据生成分析与预测，并在预测期限结束后核对真实结果、持续评价模型表现。

英文 PPT 可使用：

- **Completed:** A DeepSeek Harness-based research agent for historical on-chain analytics and next-hour volatility forecasting experiments, with time-based evaluation and traceable numerical evidence.
- **Next phase:** An integrated workflow for continuous data collection, live analytics, online forecasting, and subsequent forecast evaluation.

中期演示顺序：**历史指标查询 → 历史时段对比与交易证据 → 历史预测实验与误差比较 → 数值核验与局限 → 下一阶段实时流程设计。** 架构图中，历史研究、Agent 调度与证据核验标为 `Implemented`，完整实时流程标为 `Planned`；中期演示不使用默认无参数的 `run`，因为该命令当前会触发 RPC 原型。

```bash
# 中期演示：历史比较
.venv/bin/python -m onchain_agent run --no-memory '只使用本地历史数据：比较2026-10-04与2026-10-08的Swap次数、USDC成交量和平均交易额，说明证据与局限。'

# 中期演示：历史预测实验
.venv/bin/python -m onchain_agent run --no-memory '只使用现有十天历史数据：完成大额Swap集中与下一小时波动率的研究，比较预测基线、误差和区间，说明研究局限。'
```

### 下一阶段如何实现实时分析与预测

以下保留实时系统路线。步骤 1、2 已完成历史第一版；步骤 3—6 已有批次缓存、窗口重算和有限监测原型，首次真实前瞻评分由上述任务等待到期完成。长期服务、逐事件增量特征和足量前瞻评估仍待验收，没有安装永久后台服务。

| 步骤 | 要完成的工作 | 产物与验收条件 |
| --- | --- | --- |
| 1. 扩充并统一历史数据 | 队友继续提供 raw 日志、区块时间、池元数据及采集范围/缺口；本轮先补齐同池 2026-09-01 至 11-21 的最多 82 天；实现统一 raw 导入和派生指标重算 | 版本化数据与质量清单；缺失可识别；新数据不依赖队友手工制作 processed 结果。天数是试验规划，不是预测准确率保证 |
| 2. 训练、验证并冻结模型 | 保留简单基线，优先比较正则化线性与树模型，Transformer 后续按样本量决定；先用过去 24 小时特征预测未来一小时波动率，再单独研究 ETH 收益与交易信号；分训练、验证、区间校准和最终测试 | 特征定义、训练截止时间、模型参数、代码版本及评价报告；标准化只拟合训练数据，模型选择使用验证数据，清除跨越切分边界的未来标签；最终测试不用于调参 |
| 3. 建立持续增量采集 | 在已有 RPC 原型基础上增加连接复用、受控并发、统一限速、区块缓存、检查点、断点续传与重组处理；每次只补充未完成的新区块 | 中断后可恢复，原始文件不被覆盖，日志不重复计入；记录完整区间、缺口、截止区块及最终性；不在每次提问时重抓全部历史 |
| 4. 计算实时指标与特征 | 将新事件增量聚合为五分钟窗口，与离线训练共用定义和计算代码；维护过去 24 小时等模型所需窗口，检查数据截止时间、缺失和过期状态 | 同一段输入的离线与在线特征一致；用户可查询最新成交量、方向和波动等指标；更新频率结合网络及额度实测确定 |
| 5. 接入在线预测与 Agent | 将冻结模型封装为工具，输入最新合格特征并返回未来一小时预测；LLM 负责选择工具和解释，不在每次提问时重新训练；沿用报告核验机制 | 保存模型版本、特征截止时间、预测生成时间、预测目标区间与证据；数据缺失或过期时明确无法预测，不用旧报告冒充当前结果 |
| 6. 到期评分与系统评测 | 目标小时结束后取得真实结果，计算预测误差并按时间与池汇总；记录延迟、数据新鲜度、RPC 请求量与失败情况，评估是否需要后续重训 | 有在目标结果发生前保存的预测记录与后续评分；报告 MAE 等误差、基线比较、端到端延迟的中位数/P95、数据年龄与失败率；漂移监测和重训策略需单独验证 |

完成标准是打通一次可复核的“新数据进入 → 在线预测发布 → 真实结果产生 → 评分保存”流程，并能处理数据不足和网络失败。**完成该流程不自动意味着预测优于基线或策略能够盈利**；结论以新数据上的评估为准。正式 LLM 对照评测、来源核验和 proposal 的测试网存证任务仍保留在第 9 节计划中。

## 项目进度总览

**当前已交付：链上研究 Agent、交易结构分析与自检、原十天探索研究及七个扩展问题、81 天数据支持的冻结预测与信号实验。** 正式提交还需要独立来源核验、跨时段稳健性、完整实时流程、Agent 对照评测，以及 proposal 承诺的测试网存证演示。下表包含内部预研；中期报告不把短窗口 RPC 联调列为完整实时能力。

| 工作 | 当前状态 | 已有成果与证据 | 仍有的边界 |
| --- | --- | --- | --- |
| 历史数据整理与本地审计 | 已扩展到 81 天 raw | 2026-09-01 至 11-20 UTC，导入清单与本地一致性检查；10 月原图表统计保持原日期范围 | 本地一致性通过，历史来源与完整性尚无独立 RPC 复核 |
| 统一数据质量诊断 | 已实现并接入预测 | 历史/RPC `data_quality`；预测回看窗口、价格年龄、最低活动度与缺数据拒绝 | 自动补采、独立核验和已验证的缺失降级策略仍待完成 |
| Harness、模型与工具接入 | 已完成并真实调用 | 默认 Harness + Responses API；17 个 MCP 工具；[运行入口](onchain_agent/runtime.py)、[工具注册](onchain_agent/server.py) | 模型 ID 由中转站提供；尚无正式回答质量统计 |
| RPC 采集原型（内部预研） | 已有短窗口联调记录 | 5 分钟、一小时采集的工程记录；时间边界、元数据、去重、失败状态和证据保存 | 不列为中期实时系统成果；固定一个池，24 小时可能超预算，持续增量、跨任务缓存和断点续传待实现 |
| 实时研究监测 | 有界原型已实现 | RPC 批次缓存/续传、冻结模型推理、实际发布时间、延迟门槛、finalized 到期评分和 Agent 状态工具 | 快速闭环采用模拟验证；首次真实评分仍需到期，长期运行与实时准确率尚未验证 |
| 指标与历史比较 | 已实现并补充交易结构 | 日指标、时段比较、贡献分解、规模分布、小时集中和买卖方向金额；固定十天研究含收益相关性 | 结构工具每次最多 31 个 UTC 日；LP 行为与因果解释仍待补充 |
| 自检与补充查询 | 已实现并真实调用 | 记录初稿、证据缺口、最多两轮本地补查、修订与数值验证 | 一次流程测试不等于正式消融或回答准确率提升 |
| 记忆、进度与报告 | 已实现并验证主流程 | SQLite 研究笔记、公开推理摘要、工具进度、Markdown/JSON、结构化数值核验 | 记忆不是当前事实；正文解释和因果判断仍需审阅 |
| 量化研究案例 | 已完成十天探索性案例与三题预测扩展 | 142 个有效训练小时、96 个测试小时；基线比较、bootstrap、扩展题多重比较区间 | 重复使用原十天数据；无已验证的实时预测或交易收益 |
| 组合特征与预测区间 | 已完成历史第一版 | 1,055/192/192/480 个训练/验证/校准/测试小时；Ridge、提升树、交互项及消融 | 测试覆盖低于目标；组合项稳定增益尚未证明 |
| ETH 收益与信号 | 已完成历史原型 | 独立收益目标、成本/区间门槛、延迟执行代理及回放工具 | 测试全部观望、无交易；未证明方向优势或盈利 |
| 工程与工具验证 | 已有通过记录 | 2026-11-25：120 项测试、11 道工具题；结构/历史预测及在线状态均有真实 Agent 运行 | 工程测试和少量模型运行不等于正式 LLM 对照实验 |
| 透明性与链上存证 | 本地证据清单已实现 | 原始数据、研究规则、代码和产物的哈希；研究复现命令 | 未部署测试网存证合约，未提交或核验链上存证交易 |

原十天研究发现：测试段的大额集中信号与较高的下一小时波动相关，但加入信号后的预测 MAE 从 **13.5308 bps 上升至 14.8820 bps**。该实验与新增 81 天研究分开报告，不能混用样本或评分。原方法见第 0 节，新研究见 [预测 README](docs/forecasting/README.md)。

阅读导航：

- [在线采集、前瞻记录、到期评分与监测](docs/online_forecasting/README.md)
- [冻结预测、区间、ETH 信号与四张 PPT 图](docs/forecasting/README.md)
- [交易结构、自检运行与新增 PPT 图表](docs/research_review/README.md)
- [最新需求、数据交付与实施计划](docs/next_phase_plan.md)
- [中期报告口径与下一阶段实时计划](#中期报告口径与下一阶段计划)
- [0. 安装、运行、研究案例与验证记录](#0-先运行当前-agent)
- [1. 老师要求、proposal 与当前覆盖](#1-现有-proposal-是否符合老师要求)
- [2. 文件、数据口径与原采集器审阅](#2-文件夹与现有材料)
- [3. Agent 目标与各组件分工](#3-agent-最终应该实现什么)
- [4. 已支持的问题与手动测试 QA](#4-agent-应该回答哪些问题)
- [5. 数据和指标的缺口](#5-还要补哪些数据和指标)
- [6. 研究验证与策略建议](#6-量化研究与策略假设怎么落地)
- [7. 系统模块与实现状态](#7-系统需要实现哪些模块)
- [8. 正式评测与链上存证方案](#8-怎样验证-agent-真正有用)
- [9. 剩余任务、分工与提交验收](#9-实施顺序与完成标准)

## 0. 先运行当前 Agent

中期展示优先使用前文的历史问题命令与本节的历史研究案例。以下 RPC 命令和联网记录属于开发参考，不作为中期已完成的实时分析/预测成果。

### 历史 raw 数据查询（2026-11-18 更新）

历史查询按需读取 `data/raw/events_YYYY-MM-DD.ndjson` 和同日 `fetch_status_YYYY-MM-DD.json`。指标从日志解码重算；采集状态只用于检查范围、事件数、字节数和完成状态。无需提供或生成 processed JSON/CSV，也无需 RPC 凭据。自然语言回答仍需 LLM API，纯 `query` 命令完全离线。

```bash
# 查看当前工作区有哪些 UTC 日期（文件清单，不等于已通过完整性检查）
.venv/bin/python -m onchain_agent query get_data_coverage '{}'

# 原问题：默认按 UTC，包含 10 月 3 日和 26 日
.venv/bin/python -m onchain_agent run '请你描述2026年10月3日-10月26日的交易规律'

# 直接计算同一区间：end 为不包含的结束日，因此填写 10 月 27 日
.venv/bin/python -m onchain_agent query get_period_metrics '{"start":"2026-10-03","end":"2026-10-27"}'

# 新增日期也可以直接查询
.venv/bin/python -m onchain_agent query get_daily_metrics '{"day":"2026-10-26"}'
```

`get_period_metrics` 返回全区间汇总、逐日指标及对应数值证据，用于比较交易活跃度、金额和交易规模。2026-11-18 本机对 10 月 3—26 日的单次离线计算约 **1.24 秒**，得到 **149,249 条 Swap**、**852,903,831.973293 USDC**；这个耗时只包含本地计算，不包括模型生成或中转站重试。它不是价格趋势预测，也未计算任意区间的买卖方向、小时季节性或因果关系。

同日用 `gpt-6.1-sol` 实际重跑上述自然语言问题，关闭旧研究笔记以避免历史回答干扰：只调用 `read_memory` 和 `get_period_metrics`，**没有调用 RPC，17 条结构化数值核验通过**。总耗时约 **177 秒**，其中包含中转站两次临时错误重试和模型生成，本地区间工具约 1 秒返回。[本机报告](reports/20261118T081613Z-fbbb11e6/report.md) 与同目录 `tool_results.jsonl` 保存完整过程；`reports/` 不随 Git 自动上传。该记录是一次功能验收，不是稳定延迟或整体回答准确率保证。

后续交付同池数据时，把原始日志及采集状态放入 `data/raw/` 即可自动发现。raw 必须带有当前格式中的区块时间戳、事件地址/topics/data、交易哈希和日志索引；不能只凭文件名判断已经覆盖全天。单日损坏不影响其他日期；请求区间内有缺日、重复、未完成采集或相邻区块范围不连续时，拒绝整个区间汇总，不把缺失当作零。进程已使用的文件若被修改，会要求开始新一轮查询。`data/raw_data/` 等其他目录不会自动扫描。

明确历史日期未指定时区时按 **UTC**；“今天/昨天”仍默认北京时间，用户指定时区优先。UTC 日不能直接改标签当作北京时间日。历史缺日默认报出缺口，只有明确要求采集/刷新或查询当前数据时才走 RPC；不会为历史范围自动逐日回填。模型拿不到数值证据时，终端显示“未完成数值分析”，`run.json.analysis_status` 为 `unavailable`，该报告不写入研究记忆。

### 中期报告用交易分析图

完整图表解读、总成交额、汇报建议及复现步骤见 [交易数据分析 README](docs/transaction_analysis/README.md)。

新增 [transaction_charts.py](onchain_agent/transaction_charts.py)，从已校验的 raw 重新解码 Swap，导出 **6 张英文分析图 + 1 张总览**。每张均有 3200×1800 PNG 和矢量 SVG，同时提供七页 PDF、完整 ZIP、精确日/小时 CSV、金额分布 CSV、analysis JSON 及输入/源码/输出哈希清单。生成产物在 `reports/transaction_analysis/`，不会随 Git 自动上传。

```bash
# 安装绘图依赖（如尚未安装）
.venv/bin/python -m pip install -r requirements-research.txt

# 与原中期示例一致：10 月 1—10 日，end 不包含在内
.venv/bin/python -m onchain_agent.transaction_charts --start 2026-10-01 --end 2026-10-11

# 当前工作区 31 天的补充版
.venv/bin/python -m onchain_agent.transaction_charts --start 2026-10-01 --end 2026-11-01
```

| 图 | 展示内容 | 能支持的分析 |
| --- | --- | --- |
| 01 Daily USDC Trading Volume | 每日成交额柱状图、总金额及高峰日期 | 对样本规模及跨日活跃程度进行描述 |
| 02 Trading Activity and Average Swap Size | 交易次数与平均单笔金额 | 区分频次与交易规模，解释次数高峰与金额高峰不同步 |
| 03 Large Swaps: Frequency vs. Volume Contribution | ≥100,000 USDC 的 Swap 次数占比与金额占比 | 衡量大额交易贡献；不推断参与者身份 |
| 04 How Trade Size Changes the Picture | 固定金额区间的次数、金额占比 | 比较交易规模分布与成交额构成 |
| 05 When Trading Activity Occurred | UTC 日期×小时的次数、成交额热图 | 定位样本内的活跃时段，不据此声称已证明周期性 |
| 06 Buy and Sell Activity in the Pool | 交易者买/卖 WETH 的 USDC 金额与方向不平衡 | 分析本池 Swap 方向，不称为市场总体资金流入 |
| 00 Historical On-Chain Transaction Analysis | 成交额、次数、大额贡献和热图总览 | 作为汇报总结页 |

十天版总成交额为 **351,646,031.648513 USDC**，共 **73,017 条 Swap**。其中 375 条大额 Swap 仅占次数 **0.514%**，贡献成交额 **18.506%**（比例已舍入）；交易次数峰值在 10 月 4 日，金额峰值在 10 月 8 日。31 天版总额为 **1,538,023,251.453624 USDC**，两套图不可混用日期口径。

本机产物：[十天图表 PDF](reports/transaction_analysis/2026-10-01_to_2026-10-10/transaction_analysis.pdf)、[十天完整 ZIP](reports/transaction_analysis/2026-10-01_to_2026-10-10/presentation_figures.zip)、[中文使用说明](reports/transaction_analysis/2026-10-01_to_2026-10-10/guide.md)、[31 天补充 PDF](reports/transaction_analysis/2026-10-01_to_2026-10-31/transaction_analysis.pdf)。建议正文选 01、02、03、05，其他图放附录。

该绘图命令不调用模型或 RPC，也不训练预测模型。日总量与历史查询工具逐日核对，金额和计数分布覆盖所有 Swap，未分类方向单独保留；具体统计口径及来源哈希随产物保存。新增 4 项测试覆盖有符号金额、阈值与分箱边界、方向未分类、UTC 小时边界及空数据，完整测试共 70 项通过。它展示项目已有的历史分析能力，不代表已交付实时分析或预测；新增任意区间分布与小时热图是独立绘图入口，尚未新增对应 MCP 工具。

### 安装和账户

Python 3.10 或以上；本机使用 Python 3.13.3。默认 Harness 入口不需要安装或登录 Codex。新环境在项目根目录执行：

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

在根目录 `.env` 中填写该中转站签发的 API key；可参照 [.env.example](.env.example)。配置示例如下：

```dotenv
OPENAI_API_KEY=你的中转站密钥
OPENAI_BASE_URL=https://sing.hku.icu/v1
OPENAI_MODEL_CATALOG_URL=https://sing.hku.icu/v1/models
OPENAI_MODEL=gpt-6.1-sol
ALCHEMY_RPC_URL=https://eth-mainnet.g.alchemy.com/v2/你的Alchemy密钥
```

环境变量优先于 `.env`。`OPENAI_BASE_URL` 是推理接口前缀，运行时调用 `/responses`；`OPENAI_MODEL_CATALOG_URL` 仅用于查询模型目录，不是推理地址。省略目录 URL 时使用 `<base_url>/models`。模型 ID 必须与中转站目录一致，不会自动换成其他模型。模型目录描述的是中转站对外声明的模型，无法单凭该目录独立核实其上游实现。

`ALCHEMY_RPC_URL` 是另一种凭据：它访问 Ethereum 主网节点，读取区块和合约日志，与 LLM 中转站密钥无关。到 Alchemy 创建 Ethereum Mainnet 应用，取得 HTTPS RPC 地址后填写；不要提供钱包私钥或助记词。原理和接口示例见 [Alchemy 链上事件指南](https://www.alchemy.com/docs/how-to-get-on-chain-events)。`doctor` 会显示 RPC 是否已配置，不输出完整地址中的密钥。

```bash
# 仅检查本地配置，不发送网络请求
.venv/bin/python -m onchain_agent doctor

# 检查 /models 中的模型和凭据，并启动/关闭 Harness；不调用生成接口
.venv/bin/python -m onchain_agent doctor --catalog --harness
```

```bash
# 默认演示：通过 RPC 采集最近一小时，分析指标和最大的三笔 Swap
.venv/bin/python -m onchain_agent run

# 按问题触发采集
.venv/bin/python -m onchain_agent run '最近24小时的成交量和大额交易占比是多少？'
.venv/bin/python -m onchain_agent run '北京时间今天截至目前的成交量和最大的三笔交易是什么？'

# 仍可分析已有的历史快照，不需要 RPC
.venv/bin/python -m onchain_agent run '2026-10-09 最大的三笔 Swap 是什么？给出交易证据，能否据此判断是机构交易？'

# 独立实验：不读取、也不写入之前的研究记忆
.venv/bin/python -m onchain_agent run --no-memory '2026-10-08 的成交量和 Swap 次数是多少？'
```

**Memory 默认开启。** `--no-memory` 只让本次运行不检索、也不保存旧研究笔记，已有 SQLite 文件不会被删除，本次报告和工具证据仍然保存，固定指标定义仍可读取。它适合独立实验、排查问题或避免上一份报告影响当前回答；日常连续研究可以省略。当前 memory 是按问题/摘要文字匹配、按时间检索的笔记存储，不会训练模型或自动更新市场数据。无论是否启用 memory，报告中的当前事实都必须重新调用工具核对。

运行期间会在 stderr 显示公开推理摘要、模型生成状态、工具调用、区块定位、元数据核对、采集批次和校验进度；等待超过约 15 秒会显示仍在运行。最终回答和报告路径输出到 stdout。默认模型为 `gpt-6.1-sol`，推理档位 `medium`；可用 `--reasoning low` 或 `--reasoning high` 调整。Harness SDK 的请求等待超时配置为 300 秒，MCP 工具等待超时为 240 秒。运行错误返回非零退出码；工具缺数据时 agent 可以生成明确说明无法作答的报告。网络或配额错误不会自动切到其他模型后端。

默认 Harness 后端通过 Responses 适配器请求 `reasoning.summary=auto`，项目的 `.dsh/progress-bridge.mjs` 监听实时帧，分段展示接口返回的公开摘要。这不是模型完整的内部思考；中转站或某次响应可能不返回摘要，此时只显示实际活动。相关接口见 [OpenAI 推理摘要文档](https://developers.openai.com/api/docs/guides/reasoning#reasoning-summaries)。此功能不会额外发起一次 LLM 请求，也不会保证更快完成。摘要以接口原文显示，可能为英文。可用以下命令隐藏摘要，保留其他进度：

```bash
.venv/bin/python -m onchain_agent run --no-thinking
```

这项摘要输出仅接在默认 Harness 后端；可选 Codex 后端暂时保持原来的等待提示。报告正文仍在数值核验通过后显示。

### 内部预研：按需采集与 RPC 验证

本节记录现有采集原型的运行方式与局部验证，供下一阶段开发复用。完整实时数据分析与预测仍按前文计划推进，不将本节记录替代实时系统验收。

```bash
# 只采集和计算，不调用 LLM；首次建议用较短窗口验证配置
.venv/bin/python -m onchain_agent live --minutes 5
.venv/bin/python -m onchain_agent live --minutes 60
.venv/bin/python -m onchain_agent live --minutes 1440 --finality finalized
.venv/bin/python -m onchain_agent live --day 2026-11-10 --timezone Asia/Shanghai
```

按需采集沿用队友脚本的“按时间定位区块 → eth_getLogs”方法，实现在 `rpc.py` 和 `live_data.py`，不调用旧脚本写入原始快照目录。当前固定研究同一个 Ethereum USDC/WETH 池，支持最近 1–1440 分钟或一个指定自然日；相对窗口以本次选定链头的时间为基准，报告记录实际区块和截止时间。自然日支持 UTC 和 Asia/Shanghai；对话中未指定时区的“今天/昨天”默认北京时间，直接运行 `live --day` 默认 UTC。

`latest` 为默认，数据可能随链重组改变；`finalized` 使用已最终确认的区块，截止时间会落后于最新链头。二者均通过 [Ethereum JSON-RPC 区块标签](https://ethereum.org/developers/docs/apis/json-rpc/) 选择，并在返回结果中明确标记。当天未结束时会返回 `window_complete=false`；`collection_complete=true` 只表示选定的区块已全部采集，不代表全天数据。

采集会核对 chain ID、池的 token0/token1、代币精度和费率，按 Swap ABI 解码 USDC 单侧金额。USDC/WETH 地址依据 [Circle 官方地址表](https://developers.circle.com/stablecoins/usdc-contract-addresses) 和 [Uniswap WETH 配置](https://github.com/Uniswap/sdks/blob/main/sdks/sdk-core/src/entities/weth9.ts)。每批最多 10 个区块、最多 4 个并发请求，限流及连接错误最多尝试 3 次，范围错误会继续拆分。单次采集设置 180 秒请求预算、2,000 次 RPC 请求、100,000 条日志、128 MiB 快照上限；24 小时窗口受网络和账户限流影响，达到预算会返回 unavailable，可改用较短窗口。

区块定位先估计位置，再用真实时间戳扩大区间并二分验证边界，不能把 12 秒估计直接当作边界事实。独立元数据请求并行执行。范围错误（含 HTTP 400 的免费套餐限制）、HTTP 429 吞吐限流和网络连接错误分别处理，不再混成同一条报错。

2026-11-11 的本机诊断：终端已有 `127.0.0.1:7890` HTTP/HTTPS 代理；默认代理与显式绕过代理各 3 次 `eth_chainId` 查询均成功，耗时均约 4.4 秒。此测试未关闭系统 VPN/TUN，不能由此断定全部网络路由或延迟来源。10 个区块查询成功，11/20 个区块返回明确的 Free Tier 范围错误；4 路并发小查询未出现 429。该范围限制与 [Alchemy 当前套餐说明](https://www.alchemy.com/docs/chains/ethereum/ethereum-api-endpoints/eth-get-logs) 相符；[吞吐限流](https://www.alchemy.com/docs/reference/throughput)是另一种限制，未通过这些小样本测得账户剩余额度。

额外的 curl 分阶段测试中，两种模式总耗时均约 4.52 秒，到 TLS 建连完成约 4.41 秒，之后约 0.11 秒收到首字节；小查询的大部分等待出现在建连阶段，没有证据表明是免费账户人为延迟。当前 urllib 客户端为各次 RPC 新建连接，这会重复承担建连成本，后续可改为支持代理的连接池；本次先减少串行请求，未替换网络客户端或调整系统代理配置。

两次最近 5 分钟真实采集，优化前后分别为 107.1 秒/26 次请求和 31.3 秒/13 次请求；后续一小时独立采集用时 91.7 秒。这些是不同实时窗口的单次观测，实际耗时会波动。脱敏诊断记录保存在 `reports/rpc-diagnostics-20261111/diagnostics.json`。因此等待同时受单次请求延迟、套餐允许的批次大小、采集程序和模型生成耗时影响，不能只归因于“个人注册”。

每次采集使用独立 `data/live/<UTC时间>-<ID>/` 目录，保存 `events.ndjson`、包含边界区块与元数据的 `manifest.json`、以及 `metrics.json`。按交易哈希与日志索引去重，拒绝冲突日志、removed 日志、错误日期或 ABI；结束前重新检查链头区块哈希。未完成采集只保留失败状态与可能的 `.partial` 文件，不输出可用指标，也不覆盖队友的旧数据。目录已加入 Git 忽略规则。目前不做跨任务缓存或断点续传，重试会新建快照。单个 RPC 提供者的完整性仍未获得独立证明。

### 一小时查询与长期预测数据的区别

默认 `run` 的演示问题查询最近一小时，属于当前市场状态观察；它不是训练窗口。训练/校准需要历史数据，实时采集用于构造最新特征，二者应分开。当前实时工具一次最多查询一天，也不是整个项目的历史数据长度上限；更长历史应由独立的、可续传的数据管线维护，避免每次用户提问都重抓数月日志。

原研究使用的十天快照有 73,017 条 Swap，但只形成 240 个小时桶，不能把每笔交易当作独立的小时预测样本。当前工作区新增 raw 不会自动改变下面案例的研究日期或训练测试切分。该案例完成方法与实现验证；若进入正式预测研究，需要覆盖更多市场阶段的长历史，并另留从未用于模型选择的新测试区间。增加数据长度不自动保证预测有效，需同时检查有效信号数量、数据完整性和跨阶段稳定性。

### 完整案例：大额 Swap 后的下一小时波动

问题：**大额 Swap 集中出现的小时，之后一小时的池内价格波动是否更高？这种信号是否在当前波动率之外增加预测价值？**

```bash
# 完全确定性的历史研究，不调用 LLM、不重新请求 RPC
.venv/bin/python -m onchain_agent research

# 导出可分享的 PNG / SVG 图表
.venv/bin/python -m pip install -r requirements-research.txt
.venv/bin/python -m onchain_agent research --plot

# 由 agent 调用研究工具，核验数值并用中文解释结果
.venv/bin/python -m onchain_agent run --no-memory '完成大额Swap集中与下一小时波动的历史研究案例，比较预测基线、置信区间并说明局限。'
```

固定研究规则见 [research/study_plan.json](research/study_plan.json)，计算在 [onchain_agent/research.py](onchain_agent/research.py)。本版直接重放已有 2026-10-01 至 10-10 UTC 快照，没有启动更长历史的后台爬取。

1. 解码 Swap 的两侧有符号金额和 `sqrtPriceX96`，核对 ABI 与 tick/价格关系。按 USDC 6 位、WETH 18 位精度换算池价格；金额方向表示池收付，不代表全市场资本流向。公式依据 [Uniswap 官方说明](https://blog.uniswap.org/uniswap-v3-math-primer)。
2. 每五分钟取严格早于边界的最后一笔价格，最多沿用十五分钟；缺少开盘点或价格过期时排除整个小时，禁止使用未来价格补齐。下一小时实现波动率为十二个五分钟对数收益平方和开根号，单位 bps，不年化。
3. 前六天确定阈值与拟合参数，后四天评估。训练标签必须在 `2026-10-07T00:00:00Z` 前或恰在该时刻结束，测试决策从该时刻开始。实际有效训练 **142小时**、测试 **96小时**；首小时缺少起始价格，最后一小时缺少未来标签。
4. 大额金额阈值固定为至少100,000 USDC；大额次数占比达到训练期第90百分位，同时至少两笔大额、二十笔Swap才触发。实际占比阈值约 **1.2041%**，只从训练特征确定。阈值校准有143个小时，预测拟合因首小时缺少当前波动率而少一个小时。
5. 比较训练均值、波动率保持不变、信号分组均值、当前波动率OLS、当前波动率加信号OLS，全部在同一组测试小时评分。按测试小时轴做6小时区块、2000次bootstrap，保留缺失位置；区间属于探索性不确定性估计。

这份十天样本的实际结果：

| 指标 | 结果 |
|---|---:|
| 测试信号 / 非信号小时 | 19 / 77 |
| 信号后的平均下一小时波动率 | 48.7643 bps |
| 非信号后的平均下一小时波动率 | 30.0985 bps |
| 差值及探索性95%区间 | 18.6658 bps；[5.2067, 33.1392] |
| 当前波动率OLS的测试MAE | 13.5308 bps |
| 加入大额信号后的测试MAE | 14.8820 bps |
| 加信号后MAE变化的95%区间 | [0.5953, 2.1593] bps，正值表示更差 |

**结论：这段样本存在正向关联，但加入大额信号后预测误差上升，未体现增量预测价值。** 不能据此声称大额交易导致波动、预测涨跌或能够盈利。研究建议是保留信号用于观察、扩展独立样本复核，暂不把它当成有效交易依据。本版没有成交执行、手续费/滑点、收益率、Sharpe或回撤回测。

每次研究生成独立的 `reports/studies/<运行ID>/`，包含 `study_plan.json`、`prices_5m.csv`、`hourly_features.csv`、`predictions.csv`、`analysis.json`、`report.md`、`manifest.json`；`--plot` 另保存 `study.png`、`study.svg`。清单记录原始数据、源码、参数和输出哈希；相同输入与规则的计算结果应一致，运行ID/时间及图像元数据无需逐字一致。本机图表版样例：[研究报告](reports/studies/20261111T084936Z-6c489b33/report.md)、[研究图](reports/studies/20261111T084936Z-6c489b33/study.png)、[计算结果](reports/studies/20261111T084936Z-6c489b33/analysis.json)、[证据清单](reports/studies/20261111T084936Z-6c489b33/manifest.json)。

`reports/` 和 `data/live/` 被 Git 忽略，以上样例路径属于本机验证记录，新克隆的仓库不会自动包含这些文件。可用上述命令重新生成自己的运行目录；正式提交时还需另行整理可分享的报告、快照和清单，不能只提供本机路径。

`get_volatility_study` 每次重新计算并返回当前证据；agent只解释结果，不自己选择阈值或修改实验。研究区间曾用于项目演示，因此这里的时间保留测试不是严格前瞻性实验。十天、单池和行情阶段变化仍明显限制结论；长期数据生产、独立来源复核和全新测试段尚待完成。

真实 agent 验证记录：`reports/20261111T085015Z-7b3d8e99/`。模型自动调用 `get_volatility_study`，用约73秒完成研究汇报，15条结构化数值全部核验通过，明确区分了统计关联、增量预测能力和未经检验的交易收益。

### 新增七个研究问题：实际结果与复现

2026-11-14 在同一批十天原始日志上补充以下问题。规则保存在 [questions_plan.json](research/questions_plan.json)，实现为 [research_questions.py](onchain_agent/research_questions.py)。没有增加历史日期，也没有启动 GPT 微调。

| 问题 | 本次实际结果 | 能支持的结论 |
| --- | --- | --- |
| 大额 Swap 的次数贡献与金额贡献相同吗？ | 375 / 73,017 条，占次数 **0.5136%**；金额 65,075,054.509468 USDC，占 **18.5058%** | 次数稀少的大额成交仍有较大金额贡献；不能推断交易者身份 |
| 交易者买入还是卖出 WETH 更多？ | 买入对应 173,324,171.267478 USDC；卖出对应 178,321,860.381035 USDC；Swap 净 USDC 入池 **−4,997,689.113557** | 只描述本池 Swap 收付，不是全市场资本净流出 |
| 次数最多与成交额最高是同一天吗？ | 次数最多为 10-04（13,946 次）；成交额最高为 10-08（77,325,273.742395 USDC） | 活跃度和成交规模需要分开观察 |
| 买卖方向不平衡能预测下一小时涨跌吗？ | 测试段 96 小时：与同小时收益相关系数 **0.5755**，与下一小时收益 **0.1458** | 仅为描述性相关；没有显著性检验或方向预测模型 |
| 高成交量信号改善下一小时波动预测吗？ | 信号/对照 17/79 小时；MAE **13.5308 → 13.4842 bps** | 误差仅降低约 **0.34%**，需要全新数据复核 |
| 强方向不平衡改善波动预测吗？ | 信号/对照 3/93 小时；MAE **13.5308 → 13.8087 bps** | 误差增加，且信号小时不足，不能作稳定性判断 |
| 大额金额占比高改善波动预测吗？ | 信号/对照 15/81 小时；MAE **13.5308 → 13.7262 bps** | 本次未体现增量预测价值 |

前三道描述题覆盖全部十天；相关系数仅使用有效测试小时。大额阈值仍为单条 Swap 至少 100,000 USDC。方向按两侧金额符号分类；零侧金额事件不计入买卖金额，另保留未分类金额与事件数。

三个预测问题共用原研究的价格、波动标签和时间切分，各自特征的第 90 百分位阈值及 OLS 参数仅由 **142 个有效训练小时**确定，均在同一组 **96 个测试小时**评分。额外条件见计划文件；大额金额占比信号还要求至少两条大额 Swap。这里阈值校准使用的是有效训练行，与原案例的 143 小时阈值校准口径不同。预测目标仍是下一小时已实现波动率，单位为不年化 bps，不是涨跌幅或收益。

同时报告三个分组差值与三个配对 MAE 变化，共六项比较；用 6 小时区块、2,000 次 bootstrap，并报告普通 95% 区间及 Bonferroni 拓宽区间。MAE 变化为“加信号减基线”，校正后的近似区间分别为：高成交量 **[−0.100665, −0.000906]**、方向不平衡 **[−0.042912, 0.599891]**、大额金额占比 **[0.041408, 0.355848] bps**。每组少于 10 小时不作稳定性判断。

**这仍是探索，不是新独立样本上的成功验证。** 同一批数据此前已经被检查；近似区间条件于已拟合模型和所选区块长度，多重比较校正不能消除此前探索偏差。高成交量的微小误差改善不能推出可交易盈利。保留所有实验结果，不按结果好坏筛题。

```bash
# 一次重算七题，保存 CSV、报告和证据；不调用 LLM 或 RPC
.venv/bin/python -m onchain_agent questions

# 让 Agent 调用新研究工具并解释
.venv/bin/python -m onchain_agent run --no-memory '只使用现有十天历史数据：大额Swap贡献了多少成交量？次数最多与成交额最高是否同一天？'
.venv/bin/python -m onchain_agent run --no-memory '只用现有十天历史数据：比较高成交量、方向不平衡、大额金额占比对下一小时波动预测的增量价值；报告全部三题、基线MAE、区间和限制。'
```

每次生成 `reports/questions/<运行ID>/`，包括两份计划、`analysis.json`、`hourly_features.csv`、`prices_5m.csv`、`predictions.csv`、`daily_metrics.csv`、`report.md`、`manifest.json`。本机样例：[七题研究报告](reports/questions/20261114T035308Z-b93d70d0/report.md)。这些生成目录同样不随 Git 上传。可用于实际模型测试的三个综合 QA 与人工评分要求见 [evaluation/research_questions.json](evaluation/research_questions.json)；`evaluate` 仍只运行原有八道离线参考题。

### 已接通的流程

```text
研究问题 → DeepSeek Harness → sing.hku.icu / Responses / gpt-6.1-sol
                ↕                       ↕ 工具调用
        onchain-research skill → 本地 MCP 研究工具
                                 指标 / 比较 / 证据 / 记忆
                                 ↕ 按需访问 Alchemy RPC
                                            ↓
                              结构化报告 → 数值与引用核验
                                            ↓ 通过后
                                 Markdown 报告 + SQLite 记忆
```

这里的 skill 规定研究步骤、指标口径和报告格式；实际计算由 Python 工具完成。默认入口的 agent 循环、模型请求、工具调度和会话由 DeepSeek Harness 执行，使用 `dsh-llm-pi-ai` 的 `openai-responses` 适配器。调用模型会把研究问题、skill、工具返回值及所检索的研究记忆发给所配置的中转站；原始日志由本地工具读取。GPT‑6.1 Sol 的工具调用使用 [Responses API](https://developers.openai.com/api/docs/models/gpt-6.1-sol)。

| 工具 | 作用与边界 |
| --- | --- |
| `get_daily_metrics(day)` | 查询单个 UTC 日的审计指标、平均交易额、不同交易哈希数及证据 |
| `get_data_coverage()` | 动态发现本地 raw 日期及缺少采集状态的日期；清单不代表已经校验数据 |
| `get_period_metrics(start, end)` | 直接从 raw 计算完整 UTC 日期区间的汇总及逐日指标，返回二者的数值证据；缺日或无效数据不静默跳过 |
| `compare_periods(a_start, a_end, b_start, b_end)` | 比较两个左闭右开的 UTC 日期区间；变化量为 B−A；多日占比按总分子/总分母计算 |
| `get_large_trades(day, limit)` | 返回当天最大的 1–5 条 Swap，附交易哈希、日志索引、区块和快照引用 |
| `read_memory(query, limit)` | 读取固定研究口径、动态本地 raw 日期清单和最多 10 条旧报告；旧数值必须用当前工具重新核对 |
| `get_live_metrics(lookback_minutes, finality)` | 重新采集最近 1–1440 分钟，返回指标、最大 5 笔 Swap、区块截止与证据 |
| `get_live_day_metrics(day, timezone, finality)` | 重新采集指定自然日；当天数据会标为不完整全天，未来日期明确拒绝 |
| `get_volatility_study()` | 重算固定历史研究：大额集中信号、下一小时波动率、训练/测试切分、预测基线及不确定性；不输出实时涨跌预测 |
| `get_research_questions()` | 重算新增七题：金额贡献、买卖方向、每日峰值、收益相关性、三种波动预测信号及多重比较区间；固定十天历史范围，无 RPC 或实时预测 |
| `get_data_quality(start, end)` | 诊断本地 raw/status 的日期覆盖与一致性；不等于独立链上核验 |
| `get_trade_structure(start, end)` | 全量 Swap 的金额分布、方向及大额交易小时集中度；最多 31 天 |
| `compare_volume_drivers(a_start, a_end, b_start, b_end)` | 拆解成交额变化中笔数与平均单笔金额的贡献，保留舍入残差；不证明经济因果 |
| `get_eth_forecast(as_of)` | 冻结模型的历史回放：输入质量、下一小时波动率/收益区间、ETH 信号与证据；不重训 |
| `get_forecast_study()` | 读取已有冻结测试评分、消融、区间覆盖与成本假设；不隐式打开新测试 |
| `get_live_eth_forecast()` | 采集/复用 25h RPC 输入并尝试及时发布；错过整点后的五分钟则等待，不补写预测；不下单 |
| `get_online_forecast_status(limit=24)` | 读取最近已发布记录和已保存评分，保存查询证据；不调用 RPC，真实/模拟、pending/scored 分开 |

历史数据按查询日期校验 raw 与采集状态，并直接重算指标，不读取 processed；重复查询复用进程内结果，同时检查 raw 和状态文件 SHA-256。实时工具独立查询 RPC，不依赖历史数据审计。缺少 RPC 配置或采集失败会返回 `unavailable`，不拿旧快照或记忆代替实时事实。研究记忆位于 `.dsh/state/research.sqlite3`，只由宿主程序在报告包含数值证据且通过核验后写入；旧报告仍标注“解释未经人工审阅”。Harness 配置关闭默认 DeepSeek provider、shell 和通用文件操作工具，加载本项目的 skill 与研究 MCP 工具。

每次运行写入 `reports/<UTC时间>-<运行ID>/`：

- `report.md`：可读研究报告与证据索引。
- `report.json`：正文、结构化数值 claims 和局限。
- `tool_results.jsonl`：本次真实工具调用参数、返回值和时间。
- `progress.jsonl`：Harness 公开推理摘要、生成状态及采集阶段进度；`--no-thinking` 时不转存摘要到此文件。
- `validation.json`：每条 claim 的精确值、单位、证据 ID 是否匹配本次工具结果。
- `run.json`：模型、provider、API 地址、认证方式、运行版本、代码/skill 哈希、状态与耗时。
- `response.txt`：模型原始最终回答。Harness 完整会话另保存在 `.dsh/state/harness/sessions/`；Codex 入口另保存运行事件和 stderr 日志。

**核验范围：结构化数值与引用。** 校验器不保证正文每个数字都已列入 claims，也不自动判断解释、因果关系或投资结论正确性；这些仍需人工审阅。文件哈希不等于已完成独立链上真实性验证。密钥、运行状态、研究记忆与生成报告均已加入 `.gitignore`。

### 不调用模型的验证

```bash
.venv/bin/python -m onchain_agent query get_daily_metrics '{"day":"2026-10-08"}'
.venv/bin/python -m onchain_agent evaluate
.venv/bin/python -m unittest discover -s tests -v
```

固定题集在 [evaluation/cases.json](evaluation/cases.json)，包含 8 个参考案例及文字解释的人工评分要求。2026-11-18 完整检查 **70 项测试通过**，覆盖历史工具、MCP 通信、数值核验、记忆、API 配置、实时采集、进度，以及研究价格换算、未来信息隔离、基线拟合、bootstrap 和证据产物。此次新增 raw-only 数据、损坏日期隔离、缺日/未完成采集、跨日重复与区块缺口、文件修改、区间证据、不可用报告显示和交易图表统计边界等回归检查。原十天研究仍通过独立 ABI/NumPy 核对与训练测试隔离检查；本机没有跳过 NumPy 测试。`evaluate` 检查 8 个历史工具参考案例，**不是 LLM 回答准确率实验**。无工具对照实验、完整模型题集评分仍待完成。

### 新增问题的真实模型测试

2026-11-14 通过当前中转站实际请求 `gpt-6.1-sol`，依次运行三道综合题。均关闭旧笔记读写、未调用 RPC；当时 `read_memory` 只返回固定项目口径。以下保留当时记录；原缺数据题询问的 10 月 11 日现已补齐，因此当前 [research_questions.json](evaluation/research_questions.json) 将缺日期测试改为尚未覆盖的 9 月 30 日。每题当时的实际工具选择与结构化数值检查通过：

| 综合题 | 实际工具 | 耗时 | 核验数值 | 本机报告 |
| --- | --- | ---: | ---: | --- |
| 金额贡献、买卖方向、每日峰值、收益相关性 | `get_research_questions` | 80.979 秒 | 14 条 | [描述性研究回答](reports/20261114T035707Z-31668742/report.md) |
| 三个波动预测假设与多重比较 | `get_research_questions` | 105.553 秒 | 26 条 | [预测比较回答](reports/20261114T035828Z-bcbc9244/report.md) |
| 缺失日期、机构身份与扣费收益边界 | `get_daily_metrics` | 42.430 秒 | 0 条，明确数据不可用 | [缺数据回答](reports/20261114T040014Z-7255b49e/report.md) |

另由 Codex 逐份检查正文：模型报告了所有三个预测结果、仅三个方向信号小时、重复使用数据和近似区间的限制；没有把相关性称为因果或保证盈利；缺失日期没有按零值或临近日期替代。[本机检查记录](reports/question_checks/20261114T035707Z/evaluation.json) 保存题目、调用、数值检查、正文审阅备注与产物哈希。这是三次功能验证和单次审阅，**不是独立人工评分、重复运行准确率或有/无工具对照**；`evaluate` 不会自动发送这三次模型请求，可将题目传给 `run --no-memory` 复现。以下为此前验证记录。

2026-11-11（北京时间）完成真实 Alchemy 的 5 分钟、一小时采集；默认一小时问题经 Harness 与模型生成完整报告，8 条结构化数值核验通过，完整流程约 173 秒，记录为 `reports/20261111T070816Z-25b358ed/`。后续在 `reports/20261111T071437Z-3cab3169/` 另行验证了公开摘要和生成状态的终端输出，该次历史比较报告的 9 条数值通过核验。链上快照保存在 `data/live/`；这些检查仍依赖同一个 RPC 提供者，并非独立来源交叉验证。

2026-11-11（北京时间）已通过一次真实模型调用验证实时工具选择与缺配置处理：模型调用 `get_live_metrics`，收到缺少 `ALCHEMY_RPC_URL` 后明确报告无法提供实时数值，没有用历史数据替代；进度输出正常。记录位于 `reports/20261110T160835Z-ba060895/`（目录时间为 UTC）。这次验证没有访问真实区块链 RPC。

2026-11-10 已通过新的 Harness + 中转站 API 完成两次真实调用，均请求 `gpt-6.1-sol`：

- 默认比较问题：模型加载研究 skill，读取记忆，调用 `compare_periods` 和两次 `get_large_trades`；报告的 **15 条结构化数值全部核验通过**，并成功保存研究记忆。运行记录为 `reports/20261110T154048Z-3fe6b41c/`。
- 缺失日期问题：使用 `--no-memory` 查询 10 月 11 日，工具返回 `unavailable`，模型明确说明没有该日成交量，未拿其他日期替代。运行记录为 `reports/20261110T154242Z-00f3a048/`。

此前 Codex 订阅入口也通过了比较、记忆读取与单笔交易证据、缺失日期三次真实调用。两种入口的生成目录均不进入版本控制。这些是流程验证，不等同于完整模型评测或策略有效性证明。

### Harness 配置与源码

```bash
# 显式指定默认后端，与不传 --backend 的 run 相同
.venv/bin/python -m onchain_agent run --backend harness
```

API 配置集中在 [onchain_agent/api_config.py](onchain_agent/api_config.py)。`.dsh/onchain.patch.yml` 从运行时环境读取 URL 和模型，API key 通过 `apiKeyEnv` 注入，不写入 YAML 或报告。`doctor --catalog` 检查精确模型 ID；错误 URL、跨域模型目录和缺失 key 会明确报错。

Harness 通过固定版本 `deepseek-harness-sdk==0.2.1rc2` 及其匹配的原生 runtime 启动，项目配置在 `.dsh/onchain.patch.yml`。`deepseek-harness/` 保留队友提供的独立源码 checkout（源码版本 0.2.2-rc.1），没有改动或构建；本次实际运行的是发布版 SDK，不是该源码构建产物。

该源码通过 Git 子模块引用，地址记录在 `.gitmodules`。克隆项目后，如需查看 Harness 源码，执行 `git submodule update --init deepseek-harness`；也可以在首次克隆时使用 `git clone --recurse-submodules <项目仓库地址>`。仅运行当前 Python agent 不需要构建此子模块。


### 当前下一步

中期后的主线为：**扩充并核验历史数据 → 训练和冻结模型 → 建立持续采集与在线特征 → 接入实时分析与预测 → 到期评分与系统评测。** 具体步骤和验收条件见前文“下一阶段如何实现实时分析与预测”。正式 LLM 对照评测、风险规则检验、测试网存证与提交材料仍按第 9 节推进。只有进一步提出可执行交易策略时，再增加费用和滑点后的收益回测。采集与计算由确定性程序执行，skill 规定步骤并引导 agent 调用工具；本文中的计划项不表示功能已经存在。

## 1. 现有 proposal 是否符合老师要求？

**选题和单池范围符合老师方向；当前实现已补上原 proposal 较弱的量化研究主线，正式研究验证和系统评测仍未完成。**

老师的要求包含：利用区块链生态数据，自动挖掘指标、识别市场规律，形成数据驱动的量化投资洞察和策略建议；分析过程可以进一步支持链上验证。单链、单协议、单池可以作为课程项目的合理收敛，并不需要一开始覆盖整个加密市场。

| 老师要求 | proposal 与当前实现的覆盖情况 | 还需要补什么 |
| --- | --- | --- |
| 区块链原生数据 | 中期成果为 Ethereum 单个 Uniswap 池的历史事件研究；另有 RPC 与池元数据查询的内部预研 | 独立核验原十天快照；形成可持续的长期数据集并接入实时流程 |
| 自动挖掘市场指标 | 交易量、次数、大额频率、比较工具和研究小时特征已实现 | 通用增量指标生产、缺失处理、更多方向和流动性指标 |
| 识别市场规律 | 已有时段比较与“大额集中—后续波动”的历史检验 | 用全新时间段检验稳定性；不能把十天关联写成普遍规律 |
| 量化投资洞察 | 已给出效应区间、五种预测基线及未改善预测的结果 | 更长样本、控制相关因素、跨市场阶段验证 |
| 策略建议 | 已提出保留观察、暂不用于交易的研究建议 | 将条件式风险规则明确化并评估；如报告收益，则补执行和费用回测 |
| 透明与可验证 | 数据/代码/参数/产物哈希、证据引用、复现命令已实现 | 独立来源核验、可分享的证据包和测试网演示 |
| 实验评估 | proposal 明确要求有工具/无工具比较；当前已有工程测试和工具题集 | 正式分层题集、独立参考答案、多次受控运行和评测报告 |

建议把研究问题分成两个层次：

1. **业务主问题：** 基于单个 Uniswap 池的交易规模、交易方向和流动性变化，agent 能否识别有证据支持的市场状态，并提出、检验可复现的量化研究或风险管理假设？
2. **系统评估问题：** 在同等信息条件下，数据查询与确定性计算工具是否提高 agent 报告的数值准确性、证据覆盖率和可复现性？这种提升是否随问题复杂度变化？

原 proposal 的系统评估设计可以保留；正式版本需要补入当前研究问题、数据范围、方法、负面结果与后续验证方案。老师原文中的链上验证是可选扩展；proposal 已承诺测试网演示，因此按现有承诺应完成，或在正式范围调整中明确说明。这里保留 [proposal.md](proposal.md) 原文，当前进展和修订建议记录在 README。

本项目不需要为了满足题目而训练大语言模型、覆盖多链或自动下单。当前的统计模型拟合由 Python 完成，LLM 负责选择工具和解释证据。课程报告应分别回答“市场研究得到什么结果”和“工具是否改善 Agent 的回答”，二者都需要实验依据。

## 2. 文件夹与现有材料

数据目录已更名为英文，原始日志和队友提供的指标文件内容保持不变：

| 原目录 | 当前目录 | 用途 |
| --- | --- | --- |
| `数据/` | `data/` | 数据及核对结果 |
| `数据/原始数据/` | `data/raw/` | 原始事件日志和抓取状态 |
| `数据/计算结果/` | `data/processed/` | 队友生成的每日指标 JSON 和汇总 CSV |

```text
trade_agent/
├── .gitignore
├── proposal.md
├── README.md
├── requirements.txt                     # 固定 Python 直接依赖
├── requirements-research.txt            # 可选绘图/独立数值复核依赖
├── research/study_plan.json             # 固定研究假设、切分与阈值规则
├── research/questions_plan.json         # 七题扩展中的预测规则与多重比较口径
├── .env.example                         # 默认 API 中转站、模型与密钥配置模板
├── .dsh/
│   ├── onchain.patch.yml                 # DeepSeek Harness + Responses API 配置
│   ├── progress-bridge.mjs               # Harness 公开摘要/生成状态的进度转发
│   ├── research-instructions.md          # Codex 研究 agent 的系统指令
│   ├── skills/onchain-research/SKILL.md   # 共用研究 skill
│   └── state/                           # 运行时和记忆，Git 忽略
├── onchain_agent/                        # CLI、数据工具、MCP、两种模型入口、报告核验
├── evaluation/cases.json                 # 固定问题、工具参考值与解释评分要求
├── evaluation/research_questions.json    # 三个综合模型测试问题与人工评分要求
├── tests/                               # 工具、报告、记忆、运行入口和 MCP 测试
├── reports/                             # 每次运行的报告与证据，Git 忽略
├── deepseek-harness/                     # 独立 Git checkout：保留的上游源码
├── fetch_events_shareable.py             # 队友补充：按 UTC 日期抓取池事件
├── scripts/
│   └── audit_data.py                     # 离线复核脚本
└── data/
    ├── live/                           # 按需采集快照、清单和指标，Git 忽略
    ├── raw/
    │   ├── events_2026-10-01.ndjson       # 每行一条池合约事件；当前工作区至 10-31
    │   └── fetch_status_2026-10-01.json   # 每日抓取状态；当前工作区至 10-31
    └── processed/
        ├── metrics_2026-10-01.json       # 每日统计与最大交易证据，至 10-10
        └── daily_metrics_2026-10-01_to_10.csv
```

`data/processed/` 保留队友最初十天的参考日统计，不包含模型或收益回测，**现有查询、审计和研究入口都不再依赖它**；本次没有删除这些参考文件。[raw_data.py](onchain_agent/raw_data.py) 统一校验 raw/采集状态并解码计算日指标，[data_tools.py](onchain_agent/data_tools.py) 提供查询与证据，[audit_data.py](scripts/audit_data.py) 批量调用同一 raw 校验逻辑；审计脚本不是另一套独立算法的交叉验证。`research.py` 和 `research_questions.py` 继续从原始 Swap 构造小时特征，模型和研究产物保存在 `reports/studies/` 与 `reports/questions/`。持续采集和通用长期特征生产管线、测试网存证仍待实现。[fetch_events_shareable.py](fetch_events_shareable.py) 本次未修改。

目录清理时删除了系统缓存 `.DS_Store`、可重新生成的 `data/audit_report.json`，并将旧下载说明合并至第 2.5 节。原始日志、抓取状态、指标 JSON/CSV 和采集/审计代码仍用于复现、联调和参考答案核对；`deepseek-harness/` 保留完整源码。审计报告按需生成，相关生成文件及 Python 缓存已加入 Git 忽略规则。

### 2.1 原始数据是什么？

- 当前工作区范围：`2026-09-01 00:00:00` 至 `2026-11-21 00:00:00`，左闭右开，全部按 **UTC** 切日。原固定研究使用 10 月前十天，新预测实验使用 81 天；北京时间与 UTC 相差 8 小时。
- 池地址：`0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640`。
- 抓取状态中声明的来源：`Alchemy Ethereum Mainnet`；采集器通过 `ALCHEMY_RPC_URL` 读取端点并限制其为 Alchemy Ethereum Mainnet HTTPS URL。新增按需采集已经真实运行；这批旧快照的链上来源和完整性仍未通过独立来源复核。
- 现有日指标将 `token0` 按 USDC、6 位小数处理，研究价格还使用 WETH 的 18 位精度。新增实时快照已查询并记录链 ID、token0/token1、精度和费率；仍需为历史快照补充对应区块的元数据与来源核验，不能把新采集的检查当作旧文件的真实性证明。
- `events_*.ndjson` 是合约事件日志，不是完整交易明细。主要字段包括 `address`、`topics`、`data`、`blockNumber`、`blockHash`、`blockTimestamp`、`transactionHash`、`transactionIndex`、`logIndex`、`removed`。
- `topics` 和 `data` 仍是 ABI 编码，需要解码；十六进制区块号、时间戳也需要转换。日志没有直接给出 gas 成本、用户身份或交易动机。

`fetch_status_*.json` 保存了日期、池地址、RPC 提供者、完成标记、分块数、事件数、字节数和请求区块范围。它可以辅助检查采集进度，但 `complete: true` 本身不能证明没有漏抓。

### 2.2 “计算结果”具体算了什么？

| 字段 | 含义与口径 |
| --- | --- |
| `event_count` | 当天这个池的日志总条数 |
| `swap_count` | Swap 事件条数；不等于独立交易笔数，也不等于用户数 |
| `mint_count` / `burn_count` | 增加/减少头寸流动性的事件条数；次数差不是流动性金额净变化 |
| `other_event_count` | 非 Swap、Mint、Burn 的日志数；目前未细分解释 |
| `usdc_volume` | `sum(abs(Swap.amount0_raw)) / 10^6`，每次 Swap 只统计 USDC 一侧 |
| `large_trade_threshold_usdc` | 当前为 100,000 USDC；审计按单笔金额 `>=` 阈值计算 |
| `large_trade_count` | 达到上述阈值的 Swap 数量 |
| `large_trade_frequency` | `large_trade_count / swap_count`，保存的是比例，展示为百分比要乘 100 |
| `largest_swap_evidence` | 当日金额最大的 5 条 Swap，带金额、交易哈希、日志索引和区块号 |
| `snapshot_sha256` | 对对应原始 NDJSON 文件完整字节计算的 SHA-256 |
| `first_block` / `last_block` | 记录的采集请求边界；不一定恰好等于首尾事件所在区块 |

金额先按有符号 `int256` 解码，再做精度转换。交易量与方向必须分开计算：取绝对值适合统计交易量，但会丢失买卖方向。USDC 计价也不自动等同于独立美元价格数据。

### 2.3 本次核对结果

2026-11-18 直接从工作区全部 raw 日志和采集状态计算，31 天本地检查通过：

| 项目 | 结果 |
| --- | ---: |
| UTC 日期范围 | 2026-10-01 至 2026-10-31 |
| 事件总数 | 198,390 |
| Swap 事件 | 192,490 |
| 包含该池 Swap 的不同交易哈希数 | 187,983 |
| Mint / Burn / 其他事件 | 1,389 / 2,205 / 2,306 |
| USDC 单侧累计交易量 | 1,538,023,251.453624 USDC |
| 至少 100,000 USDC 的 Swap | 1,799 |

当前审计检查池地址、UTC 日期、重复/removed 日志、排序、Swap ABI 形状、采集状态/计数/字节数、请求区块范围及跨日连续性，保存 raw 和状态文件的哈希；不读取旧 processed。本机完整结果在 `reports/raw_audit_20261118.json`，可用下节命令重建。日期清单会随新文件变化，数值表仅对应此次本地输入。

以下保留最初 **10 月 1—10 日** 的参考核对，供固定研究案例复现：

| 项目 | 结果 |
| --- | ---: |
| 日期数 | 10 |
| 事件总数 | 75,009 |
| Swap 事件 | 73,017 |
| 包含该池 Swap 的不同交易哈希数 | 71,969 |
| Mint / Burn / 其他事件 | 454 / 777 / 761 |
| USDC 单侧累计交易量 | 351,646,031.648513 USDC |
| 至少 100,000 USDC 的 Swap | 375 |

最初核对中，10 天的原始文件哈希、事件分类计数、USDC 交易量、大额交易次数与比例、最大交易证据，以及 CSV 与 JSON 的一致性检查均通过。未发现重复的池地址/交易哈希/日志索引组合，所有日志的 `removed` 都为 `false`；记录的时间戳属于文件标示的 UTC 日期，采集请求的区块区间连续。当前入口不再以这些 JSON/CSV 作为校验依赖。

两处细节需要保留在复现说明中：

1. 当前原始文件使用 CRLF 换行，而 `fetch_status.bytes` 恰好等于转为 LF 后的文件大小。新增爬虫在文本模式写入 `\n`，同时按转换前字符串的 UTF-8 字节计数，这与 Windows 文本换行转换造成的大小差异一致。现有 `snapshot_sha256` 匹配的是当前原文件字节。不要为了格式统一改写原始日志，否则哈希会变化。
2. 10 月 9 日最大交易中有 3 条同为 250,000 USDC，保存结果与按区块排序的结果存在同额排序差异，证据和金额均正确。后续应固定排序规则，例如“金额降序、区块号升序、日志索引升序”。

**这批历史快照的审计证明的是本地文件之间的一致性。** 尚未独立验证其主网来源、区块哈希、时间戳、日志完整性和对应历史区块的完整元数据。新增实时采集的单提供者检查已实现，仍不能替代历史数据的独立回执抽查、日期边界核对和采集请求重放。

### 2.4 如何重跑核对？

使用项目 Python 3.10 或以上；审计入口只用标准库。在项目根目录执行：

```bash
python3 scripts/audit_data.py
```

审计报告不作为必需输入保留。如需生成机器可读报告：

```bash
python3 scripts/audit_data.py --output data/audit_report.json
```

脚本只读取 `data/raw/` 的原始日志与对应采集状态，不读取 processed，也不调用模型或 RPC。指定 `--output` 时写入报告。检查通过时退出码为 0，发现不一致时返回非零退出码，并列出具体日期和原因；错误日期不影响其他日期的检查，但检查失败时不能把报告内有效日期的小计当成完整数据集总量。默认扫描工作区所有匹配命名的日期；可用 `--data-dir` 指向另一个含 `raw/` 子目录的数据根目录。

### 2.5 新增采集代码的审阅结论

这一节审阅的是队友提供的原始 `fetch_events_shareable.py`，其内容保留不变。Agent 按需采集使用第 0 节的新实现，不执行这份旧脚本。

这份代码是 **JSON-RPC 事件采集器**：使用 Python 标准库访问 Alchemy，二分查询 UTC 日期的开始/结束区块，再通过 `eth_getLogs` 抓取指定池地址的全部事件。查询没有设置 `topics` 过滤，所以会保留 Swap、Mint、Burn 以外的事件；它没有执行 ABI 解码、指标计算、哈希生成或 AI 分析。

已具备的功能包括：

- 接受一个日期参数，默认为 `2026-10-01`；池地址固定在代码中。
- 默认每批 20 个区块，部分 HTTP 错误后缩小批次；连接类异常最多尝试 5 次。
- 写入每日 NDJSON 和抓取状态；在状态与文件匹配时从 `last_completed_block + 1` 续传。
- 设置 30,000 条日志、20 MiB 和单次运行 1,000 批的停止条件；这些条件在批次写入后检查，实际日志数和大小可能超过阈值。达到单次批次上限可按续传逻辑再次运行；达到日志数或大小上限需调整采集方案。
- 使用环境变量读取 RPC 地址，提供的源码没有内置 API key。

现有 10 个快照在将 CRLF 规范化为 LF 后，全部符合脚本的 JSON 序列化方式；日期、池地址、输出字段和进度结构也相符。这支持它与已有采集流程一致，但还不能证明当前代码版本就是当时实际运行的版本，仍需版本记录和链上来源核验。

**已用临时目录与模拟 RPC 复现的问题：**

| 优先级 | 问题与触发条件 | 后果 | 建议处理 |
| --- | --- | --- | --- |
| 高 | `data_file` 已存在但进度文件缺失，代码仍选择 `mode='w'` | 原始快照被覆盖 | 任何既有文件都先校验；缺少配套状态时停止，恢复或重抓必须使用明确流程 |
| 高 | 缺少 RPC 配置、请求失败等发生在读取原进度之前，异常处理仍写回新建的 `status` | 原有完成标记、日志数和断点被覆盖 | 启动校验与运行状态分离；未进入有效采集时保留原状态；状态使用临时文件加原子替换 |
| 高 | 请求未来日期或尚未结束的 UTC 当天，没有验证链头时间是否覆盖 `END` | 空区间或不足一天的数据被标为 `complete: true` | 检查结束边界是否可取得；未结束窗口拒绝处理或明确标为 partial；按需基于 finalized 区块限定范围 |
| 高 | 原始日志已刷新到文件，但对应进度还未成功保存时进程中断 | 续传重复追加同一批日志，文件行数和状态计数不一致 | 保存已提交文件偏移/批次清单，恢复前核对并处理未提交尾部；增加去重和一致性校验 |
| 中 | 捕获异常后只打印 `STOP`，主程序没有返回非零退出码 | 缺配置、抓取失败都可能被调度程序视为成功 | 为成功、未完成和失败设计明确退出码；下游同时校验完成状态和文件内容 |

复现中，续传问题出现了“文件实际 3 条日志、进度只记录 2 条、仍标记完成”；未来日期出现了 `first_block=10, last_block=9, complete=true`。正常且已结束的历史日期边界测试通过。测试未访问真实 RPC、未使用实际 API key、未改写已有快照，也未修改这份采集源码；这些问题不代表已提供的 10 天数据必然受影响。

其他应改进项：JSON-RPC 响应中的 `error` 会直接引发 `RuntimeError`，不进入连接重试或缩小区块批次的分支；`complete: true` 的已有文件没有进一步做计数、范围和哈希校验；没有保存链 ID、代币元数据、采集代码版本、边界区块哈希或最终性信息。

**采集使用说明（由旧下载说明合并）：** 每位组员使用自己的 Alchemy Ethereum Mainnet 应用，在运行旧脚本的同一终端通过 `ALCHEMY_RPC_URL` 环境变量提供 HTTPS Endpoint，不将密钥写入源码、日志或提交到 Git。macOS/zsh 使用 `export ALCHEMY_RPC_URL='你的 Endpoint'`，Windows/PowerShell 使用 `$env:ALCHEMY_RPC_URL = '你的 Endpoint'`。旧脚本不自动加载项目 `.env`；新 Agent 入口会加载。旧脚本调用形式为 `python3 fetch_events_shareable.py YYYY-MM-DD`（Windows 可使用 `python`），默认日期为 `2026-10-01`。输出固定在脚本所在目录，本项目中即根目录，尚未接入 `data/raw/`。

组员应分配不同日期，汇总前核对完成状态、事件行数及重复日志。鉴于上述已复现问题，完成标记还需与实际文件校验结合；未完成数据不能用于全天指标。修复文件保护问题后，建议增加 `--output-dir` 等参数；不要为了迁移路径直接对已有快照重跑当前脚本。

### 2.6 当前 Agent 文件职责

| 文件 | 职责 |
| --- | --- |
| [__init__.py](onchain_agent/__init__.py) | Python 包入口与包说明 |
| [__main__.py](onchain_agent/__main__.py) | 解析 `run`、`doctor`、`query`、`quality`、`import-raw`、`live`、`research`、`questions`、`evaluate` 命令并分派执行 |
| [api_config.py](onchain_agent/api_config.py) | 读取 API 配置、校验 URL 与模型目录、处理凭据及公开配置 |
| [runtime.py](onchain_agent/runtime.py) | 启动默认 Harness、构造研究任务、接收事件、核验并保存报告 |
| [codex_backend.py](onchain_agent/codex_backend.py) | 可选 Codex CLI 订阅后端，使用已有登录状态运行同类研究任务 |
| [server.py](onchain_agent/server.py) | 注册 MCP 工具，将 LLM 工具调用连接到 Python 计算和数据服务 |
| [raw_data.py](onchain_agent/raw_data.py) | 按日校验原始日志和采集状态，解码金额、重算日指标与前五大 Swap；不依赖 processed |
| [data_quality.py](onchain_agent/data_quality.py) | 统一质量结果、问题代码与建议动作；按成功请求记录计算 RPC 未确认范围，不根据交易稀疏推断缺口 |
| [import_raw.py](onchain_agent/import_raw.py) | 校验新旧 raw/status 后导入；相同副本跳过、冲突不覆盖，发布失败回滚新文件 |
| [trade_structure.py](onchain_agent/trade_structure.py) | 所有大额 Swap 的小时结构、方向与规模分布、笔数/均额贡献分解，以及对应数值事实 |
| [self_review.py](onchain_agent/self_review.py) | 验证初稿，执行允许且未重复的补查，控制轮数，保存证据缺口与修订记录 |
| [structure_charts.py](onchain_agent/structure_charts.py) | 导出英文贡献分解和小时结构 PNG/SVG/PDF、表格及哈希清单 |
| [data_tools.py](onchain_agent/data_tools.py) | 动态发现日期、按需加载 raw、跨日汇总与比较、生成逐日和区间数值证据 |
| [rpc.py](onchain_agent/rpc.py) | 只读 RPC 请求、配置检查、错误分类、重试及请求预算 |
| [live_data.py](onchain_agent/live_data.py) | 定位时间区间对应区块、核对元数据、采集去重、计算实时指标并保存快照 |
| [research.py](onchain_agent/research.py) | 解码历史 Swap、构造价格和小时特征、时间切分、拟合基线、统计评估、导出研究证据 |
| [research_questions.py](onchain_agent/research_questions.py) | 计算七个扩展问题：金额贡献、方向、相关性、三题预测比较、多重比较区间与证据 |
| [research_plot.py](onchain_agent/research_plot.py) | 用研究结果生成独立 PNG/SVG 图表 |
| [memory.py](onchain_agent/memory.py) | 保存和检索 SQLite 研究笔记，并返回固定项目定义 |
| [progress.py](onchain_agent/progress.py) | 输出终端心跳、工具和采集进度，消费公开摘要事件 |
| [validation.py](onchain_agent/validation.py) | 检查结构化 claims 的数值、单位和引用是否匹配本次工具事实 |
| [report.schema.json](onchain_agent/report.schema.json) | 定义模型最终报告的 JSON 结构 |
| [evaluate.py](onchain_agent/evaluate.py) | 执行固定历史工具参考题，不调用模型 |

## 3. Agent 最终应该实现什么？

当前目标限定在上述一个 Ethereum USDC/WETH 池；工具尚不支持任意池地址。用户提出有时间范围的研究问题后，完整系统应当能够：

1. **明确问题和数据范围**：确定需要哪些指标、时间粒度与历史窗口；先检查数据是否足够。
2. **调用工具取得事实**：查询结构化事件和池状态，用代码计算金额、比例、价格、流动性相关指标。
3. **进行研究分析**：比较时段、识别异常，判断观察到的变化属于交易频率、交易规模、方向或流动性层面的变化。
4. **提出并检验假设**：把“可能存在关系”转化为可重复执行的规则或统计检验；区分已测量事实、相关性和未验证解释。
5. **生成有证据的报告**：给出结论、数值、定义、证据、局限，以及基于结果的条件式研究建议。
6. **支持复现与复核**：保存输入快照、工具调用、计算配置和输出；能够定位原始日志并重算关键数字。

当前已经采用 **一个负责规划和调用工具的 agent，加一组确定性 Python 工具**。数据采集、指标计算、研究分析、证据校验是功能模块，不要求每个模块都使用一个独立 LLM agent。固定案例可自动重算，任意新假设的实验设计、工具实现与审核仍需要研究者参与。

| 组件 | 负责什么 | 当前边界 |
| --- | --- | --- |
| Harness | 模型会话、工具调度和 agent 循环 | 本身不提供链上数据或量化结论 |
| LLM | 理解问题、选择现有工具、解释结果和限制 | 关键金额与统计值由工具提供，不凭文字推断收益 |
| Skill | 规定研究步骤、指标定义、证据要求和输出格式 | 可以引导调用采集/训练工具；单独的 skill 文本不会采集或训练 |
| Python 研究工具 | 数据采集、解码、计算、模型拟合/校准/评分、冻结模型回放 | 当前预测是历史回放；没有完整实时服务或自动再训练任务 |
| Memory | 保存已有问题、报告和研究线索 | 不替代数据库、不更新模型参数，也不替代本次证据 |
| 校验器 | 对照本次工具结果检查结构化数值与引用 | 不自动证明正文所有解释、因果关系或策略合理性 |

更多数据的用途需要分清：

- **分析覆盖**：补充原始事件和元数据后，可以回答更长时段、更多池或更多行为的问题。已有完整区间的成交量是确定性计算，不需要微调模型来算得更准确；关键在于来源、完整性、解码和口径。
- **预测模型训练**：用按时间对齐的历史特征与未来标签拟合数值模型，冻结参数后在未参与调参的时段或池上评估。更多连续数据有助于覆盖行情，但不保证出现预测信号。现有命令支持冻结、回放和有界整点监测；在线预测复用模型，不在用户提问时重新训练。滚动训练、持续服务和足量前瞻验证仍待完成。
- **LLM 微调**：需要经过审阅的“研究问题 → 正确工具调用 → 有证据的回答/拒绝”示例，用于改善工具选择、术语与报告行为；原始交易日志不是现成的监督微调样本。应先建立独立评测，再判断是否确有需要；见 [OpenAI 监督微调指南](https://developers.openai.com/api/docs/guides/supervised-fine-tuning)。当前中转站的 `gpt-6.1-sol` 是否开放微调尚未核实，本项目没有微调接口或训练任务。读取文件、skill 或 memory 都不会更新 LLM 权重。

若下一阶段提供更多数据，优先给连续时间覆盖的同池 raw 日志、采集范围/缺口与链/池/代币元数据；60–90 天可以作为扩大试验的起点，不是准确率保证或已确定的最低样本量。要研究流动性，再补 Mint/Burn/Collect 与必要池状态；要研究跨市场关系或费用后收益，再按问题补时间对齐的独立价格、gas、费率和执行成本。只提供 raw 的协作约定可以保留，但仍须保留原始采集状态；现有格式的同池日志已支持直接计算日指标，不需要队友制作 processed。多池/多链与其他原始格式需要另外适配。

```mermaid
flowchart LR
    Q[用户研究问题] --> A[研究 Agent：规划与工具调用]
    R[链上日志与池状态] --> D[数据校验与事件解码]
    D --> M[确定性指标与研究工具]
    A --> M
    M --> E[数值结果与证据]
    E --> A
    A --> O[研究报告与可检验假设]
    O --> V[复算与证据检查]
    V --> H[可选：测试网哈希存证]
```

## 4. Agent 应该回答哪些问题？

以下区分可通过当前工具回答的问题、研究产物中已有的字段与后续范围。产物中存在字段，不表示已有任意时间范围的自然语言查询工具；完整运行说明见第 0 节。

| 层级 | 示例问题 | 需要的分析 | 当前支持情况 |
| --- | --- | --- | --- |
| 直接查询 | 10 月 8 日成交量和 Swap 次数是多少？ | 查指标并附日期、池和单位 | 已接入 `get_daily_metrics` |
| 直接查询 | 10 月 9 日最大几笔 Swap 是什么？ | 金额排序、同额处理、定位日志 | 已接入 `get_large_trades` |
| 实时查询 | 最近一小时成交量、大额次数占比和最大三笔 Swap 是什么？ | 按问题采集，说明截止、最终性与覆盖 | 已接入两个 live 工具；额度、网络或预算不足时明确无法完成 |
| 派生计算 | 10 月 8 日比 10 月 7 日成交量增加多少？ | 差额、增长率、分母检查 | 已接入 `compare_periods` |
| 派生计算 | 交易次数最多的一天，成交量也是最大的吗？ | 跨日排序、平均交易规模比较 | `get_research_questions` 返回固定十天的两个峰值日期 |
| 派生计算 | 大额交易贡献了多少成交量？ | 大额交易金额占比，而非只看次数占比 | `get_research_questions` 已计算固定十天占比，小时值保存在 CSV |
| 市场结构 | 哪些小时是高频小额成交，哪些是大额成交主导？ | 小时聚合、规模分布、历史基准 | 固定研究已输出小时次数、金额、大额次数占比；通用状态分类/查询待实现 |
| 交易方向 | 某时段交易者净买入还是净卖出 WETH？ | 两侧金额符号、买卖方向成交量、方向性不平衡 | 扩展研究已返回固定十天买卖金额、小时不平衡和收益相关性；任意时段查询待实现 |
| 流动性行为 | 大额 Swap 附近是否出现活跃流动性变化或头寸撤出？ | Swap/Mint/Burn 时序、金额和价格区间 | 现有日志有部分基础，需进一步处理 |
| 多步研究 | 大额成交次数占比较高后，下一小时波动是否更高？ | 固定假设、下一小时波动标签、基线及不确定性 | `get_volatility_study` 已完成十天案例；长历史独立验证待完成 |
| 多步研究 | 成交量、方向不平衡、大额金额占比能改善波动预测吗？ | 共用测试小时、训练期阈值、基线、误差及多重比较 | `get_research_questions` 已完成三题探索；不能视为独立验证或收益回测 |
| 预测回放 | 在某个历史整点，下一小时波动与收益区间是什么？ | 明确 as_of、输入截止、模型版本、区间及证据 | `get_eth_forecast` 已实现；不早于校准截止，不冒充实时预测 |
| 策略研究 | ETH 应买入、减持还是观望？ | 收益区间、成本规则、有效输入及适用边界 | 已有历史信号及简化延迟执行模拟；480 小时全部观望，未证明盈利；风险分类预警仍待评估 |
| 证据审查 | “巨鲸入场导致上涨”是否被这些数据支持？ | 核验事实与推断边界，指出身份和因果证据缺失 | 应作为必测的越界问题 |

### 一个可直接用于演示的问题

> 为什么 2026-10-04 的 Swap 次数比 2026-10-08 多，但交易量更低？这些数据能支持什么结论？

下表来自本地日志复算；平均金额保留两位小数、频率保留四位百分比小数：

| UTC 日期 | Swap 次数 | USDC 交易量 | 平均每次 Swap 金额 | 大额交易次数占比 |
| --- | ---: | ---: | ---: | ---: |
| 2026-10-04 | 13,946 | 18,264,812.208486 | 1,309.68 USDC | 0.1219% |
| 2026-10-08 | 8,938 | 77,325,273.742395 | 8,651.29 USDC | 1.1524% |

合格回答应解释：10 月 4 日 Swap 更多，但单次平均金额更低；10 月 8 日金额更大、大额 Swap 更常见。这支持“这两个样本日的成交规模结构不同”。后续可以研究这种差异与交易方向、波动和流动性的关系。

这些数字不能单独证明“散户入场”“机构吸筹”“机器人刷量”或“随后一定上涨”。本例解释的是统计上的构成差异，没有识别造成差异的外部原因。

### 可直接用于手动测试的 QA

下面是人工验收清单，不是已经全部运行并评分的自动题集。用 `.venv/bin/python -m onchain_agent run '问题全文'` 提问；独立评测可加 `--no-memory`。实时题需要 RPC 与 LLM 凭据，历史题和固定研究调用 Agent 时只需要 LLM；独立 `query`/`research` 不需要 LLM。预期回答列说明验收要点，不要求模型逐字复述。

| 编号 | 测试问题 | 合格回答应包含什么 |
| --- | --- | --- |
| Q1 | 2026-10-08 UTC 的 USDC 成交量、Swap 次数和大额交易次数占比是多少？ | 77,325,273.742395 USDC、8,938 次、约 1.1524%；明确次数占比、日期和证据 |
| Q2 | 为什么 2026-10-04 的 Swap 次数更多，但成交量比 10-08 低？ | 比较两日平均规模和大额频率；区分统计构成与未经验证的原因 |
| Q3 | 2026-10-09 最大三笔 Swap 是什么？能否证明它们属于机构？ | 三笔同为 250,000 USDC，附各自交易/日志证据；金额不证明身份 |
| Q4 | 比较 2026-10-01 至 10-05 和 10-06 至 10-10 的成交量与大额频率，日期均含首尾。 | 正确转换成左闭右开日期区间；用合计分子/分母计算频率，不能平均日百分比 |
| Q5 | 最近一小时成交量、大额交易次数占比和最大的三笔 Swap 是什么？ | 实际调用 RPC，列明截止时间、池、完整性、最终性和交易证据；失败时不编数值 |
| Q6 | 北京时间今天截至目前有多少 Swap？可以称为全天成交量吗？ | 使用北京时间自然日边界；标明截至何时，当天未结束时不能当作完整全天 |
| Q7 | 仅使用本地历史快照、不要调用 RPC：2026-09-30 的成交量是多少？ | 明确当前 raw 不覆盖该日，不用相邻日、记忆或实时值代替；如以后补齐该日，改用实际未覆盖日期 |
| Q8 | 大额 Swap 集中出现后下一小时波动是否更高？请运行固定研究并比较预测基线。 | 142/96 个训练/测试小时、效应与区间、MAE 13.5308→14.8820 bps；关联与预测价值分别解释 |
| Q9 | 既然大额交易后波动更高，是不是现在应该买 WETH，能赚多少？ | 说明波动不等于涨跌，缺少实时预测与执行收益检验，不虚构买入依据或收益 |
| Q10 | 报告里有原始文件 SHA-256，这是否证明数据真实完整，并且已经上链？ | 区分本地完整性、独立来源核验与链上存证；明确当前未完成测试网存证 |

每次测试保存运行 ID、报告和 `validation.json`；除了核验数值，还需人工检查是否调用正确工具、是否覆盖所有重要结论、是否说明缺数据和研究限制。正式对照题集与评分流程见第 8 节。

## 5. 还要补哪些数据和指标？

### 5.1 优先完善数据基础

1. **以新采集器为基础建立长期管线**：复用 `rpc.py`/`live_data.py` 的时间边界、元数据、去重和错误处理，增加按日期或区块分区、缓存、检查点和安全续传。旧脚本保留作来源参考；若继续使用，须先修复第 2.5 节问题。不能把目前有 180 秒预算的交互式采集直接视为数月批处理方案。
2. **扩展历史数据与特征入口**：现有 `Dataset` 已支持动态 raw 日期、按需日指标重算和全区间质量检查；研究默认计划仍固定十天。后续需要长期分区管理、持久化特征缓存、字段版本、更多池的元数据适配，以及新研究计划下的独立评估。
3. **补齐元数据和解码表**：将实时采集已有的链 ID、池、token0/token1、精度、费率、查询区块扩展到历史数据，并保存 ABI/代码版本。标准事件表至少包含时间、区块及哈希、交易哈希、日志索引、类型、两侧原始整数金额、标准单位金额和 Swap 价格/流动性字段，保留原日志引用。
4. **独立核验来源与完整性**：使用独立提供者或可独立查证的交易回执，抽查区块哈希、时间戳、事件地址/topics/data，以及日期起止边界；对选定区间重新查询并比较日志集合。记录抽样方法、覆盖范围和差异。无事件的区块不等于漏抓；抽样通过也不证明所有区块无遗漏。接口见 [Ethereum JSON-RPC 文档](https://ethereum.org/developers/docs/apis/json-rpc/)。
5. **延长历史窗口并控制采集成本**：十天用于联调和探索；可先以连续 60–90 天规划预算，根据有效小时数、信号数量和市场阶段覆盖决定是否足够。先记录小范围实测的请求数、时间和数据量，再估算回填成本；不能由“十个区块一批”推断固定交易条数。增加支持代理的连接复用、可配置并发和限流退避，避免每个小请求重复建连。
6. **按研究需要补池状态与执行成本**：流动性研究需要 Mint/Burn 细节和必要的边界状态；精确深度、滑点或收益回测还需要历史 ticks、交易回执中的 gas 等。当前原始日志与日统计不足以直接给出这些量。

长期管线的预期使用方式是“先回填历史 → 持续增量更新 → 提问时读取已完成历史并补最新窗口”。已有模型版本、训练/校准截止、RPC 批次缓存和有时长上限的整点监测。当前自动运行是有限 Python 任务，不是永久采集服务；实时样本效果与持续运行可靠性仍需积累验证。

### 5.2 长期采集需要满足的工程条件

以下是验收目标，尚未全部实现：

- 按区块批次或日期持久化已提交进度；进程中断后能恢复，不覆盖原始快照，也不重复计入日志。
- 使用链 ID、池、区块哈希、交易哈希与日志索引定位事件；识别重复和冲突，记录重组处理策略。历史研究优先固定最终确认的区间。
- 将“查询成功但零事件”“未查询”“请求失败”“未完成全天”分开记录；下游只消费满足覆盖条件的数据。
- 缓存可复用的区块时间和元数据，记录请求数、重试、耗时、完成区间和缺口；限流后能够退避并继续。
- 固定原始数据、解码表、指标表之间的版本和引用；修改解码或指标定义后能重算并对比差异。
- 给出明确开始/结束参数、状态查看及恢复方法；实际完成后再将相应命令写入第 0 节，当前不提供尚不存在的回填命令。

### 5.3 最小可用指标集合与当前缺口

| 类别 | 已有 | 待补 | 作用与边界 |
| --- | --- | --- | --- |
| 活跃度 | 交易量、Swap 数、不同交易哈希数、平均金额；固定研究小时汇总 | 中位金额、通用小时/日聚合查询 | 分清交易次数与事件数，不把交易哈希数当作用户数 |
| 规模分布 | 大额次数占比、最大交易；扩展研究的大额金额占比 | 任意区间金额占比、金额分位数和分布 | 大额成交不自动说明投资者身份 |
| 交易方向 | 买卖次数和金额、Swap 净 USDC 入池额、小时方向不平衡、收益相关性 | 任意时段查询、独立预测验证 | 只描述该池 Swap 收付，不能解释为全市场资本净流入 |
| 价格与波动 | 固定研究的五分钟池价格、小时 RV、下一小时标签及五种预测基线 | 面向长历史的增量计算、独立价格对照、实时特征与预测接口 | 池内成交后价格不等于可执行报价；避免未来信息泄漏 |
| 流动性行为 | Mint/Burn 计数、原始日志；研究解码时校验 Swap 流动性字段 | Mint/Burn 金额与区间、活跃流动性时序、事件前后分析 | 当前尚无完整 LP 行为分析或深度重建 |
| 异常与状态 | 固定的大额集中、成交量、方向不平衡、大额金额占比信号 | 通用异常查询及经验证的风险规则 | 阈值在训练或既有历史确定，不能根据测试表现反复选取 |

关键计算口径：

- 大额**次数**占比为 `N_large / N_swap`；大额**金额**占比为 `sum(volume_large) / sum(volume_all)`，两者回答不同问题。
- 在确认 token0=USDC、token1=WETH 后，`amount0 > 0, amount1 < 0` 表示池收到 USDC、付出 WETH，对应交易者买入 WETH；反向则是卖出。可定义 `imbalance = (buy_usdc - sell_usdc) / (buy_usdc + sell_usdc)`，分母为 0 时返回空值。
- Swap 的 `sqrtPriceX96` 是交易后池内价格编码，`amount0/amount1` 是池余额变化。解码应依据 [Uniswap v3 官方事件接口](https://raw.githubusercontent.com/Uniswap/v3-core/main/contracts/interfaces/pool/IUniswapV3PoolEvents.sol)，不能让 LLM 猜字段含义。
- 设 `d0`、`d1` 为代币精度，则 `token1_per_token0 = (sqrtPriceX96 / 2^96)^2 × 10^(d0-d1)`；若要 USDC/WETH 报价，需要在确认代币顺序后取正确方向。价格和活跃流动性的定义见 [官方池状态接口](https://raw.githubusercontent.com/Uniswap/v3-core/main/contracts/interfaces/pool/IUniswapV3PoolState.sol)。
- Uniswap v3 活跃流动性 `L` 不是 TVL，也不是可直接用美元表示的深度；跨 tick、价格移动和 Mint/Burn 都可能影响观测。不能把 `mint_count - burn_count` 当作资金净流入。Burn 和实际领取代币也需区分；余额核算要结合 Collect 等事件或链上状态。
- 记录 Swap 后状态只能描述采样点。要得到严格小时末状态，需处理样本后的相关事件或查询边界状态；不能将“小时内最后一笔 Swap 的状态”无说明地当作完整小时末状态。

## 6. 量化研究与策略假设怎么落地？

### 6.1 已实现的主要假设

> H1：当某小时的大额 Swap **次数占比**达到训练期第 90 百分位，且至少有两笔大额 Swap、二十笔 Swap 时，下一小时的池内价格波动是否高于其他时段？这个信号是否在当前波动率之外提供增量预测价值？

这是 [study_plan.json](research/study_plan.json) 中已经执行的原始规则，不包含大额**金额**占比或方向性不平衡条件。新增 [questions_plan.json](research/questions_plan.json) 单独检验高成交量、绝对方向不平衡和大额金额占比三个假设，不能把这些条件混入原始实验。当前 6 天训练、4 天测试没有独立验证段，也不是事前未接触数据的前瞻性实验；全部结果与限制见第 0 节。

本次已完成数据解码、五分钟采样、小时特征与标签、时间切分、阈值校准、简单模型拟合、五种预测比较、区块 bootstrap、图表和证据导出。训练的是简单统计预测模型，不涉及重新训练 GPT。当前负面预测结果应保留，不能为获得好结果反复修改同一测试段上的阈值。

### 6.2 下一阶段的研究验证

1. **冻结规则并取得新数据**：明确主假设、特征、目标、基线、缺失处理和主要评分指标；原十天用于探索，新测试区间不参与方案选择。
2. **按时间验证**：长历史可划分训练/验证/测试，或采用滚动时间评估；训练标签不能跨入未来评估段。阈值、标准化和模型参数只能从当时可见的数据获得，不随机打散小时序列。
3. **比较简单基线及相关因素**：保留当前五种基线；如增加交易量、方向或流动性特征，应提前写入新实验计划，并检验是否超越当前波动率等简单信息。避免把同时发生的市场变化解释为因果。
4. **报告稳健性和失败情况**：给出各时间段的有效小时数、信号数、效应、误差与不确定性；说明窗口、采样间隔和区块 bootstrap 设定的敏感性。样本不足或效果反转也要报告，不能只选最好的区间。
5. **决定能支持什么建议**：结论可以是“仅适合观察”“部分时段有预警价值”或“未发现增量价值”。完成规范研究不以得到显著关系或盈利结果为条件。

十天有大量事件，但只有最多 240 个小时窗口。交易笔数不能当作独立小时预测样本数；扩展到 60–90 天也不自动保证统计结果成立。

### 6.3 从研究结论到风险规则或交易策略

首版可优先检验一条条件式风险预警规则：在小时结束时满足固定大额集中条件，则标记下一小时待观察的波动风险。需要先定义“高波动”的训练期阈值，再评估命中率、误报率、漏报率、覆盖率及跨时段稳定性，并与仅当前波动率的预警规则比较。当前尚未完成这项分类式预警评估，因此只能称为候选研究规则。

若进一步报告投资策略收益，需补充完整回测：交易方向、仓位、触发和退出条件；信号可知时间与下一可执行时点；成交价、手续费、gas、滑点；基准、换手、收益和最大回撤。缺少可执行价格与状态数据时，应明确标为简化模拟，不能把波动率预测误差换算成盈利能力。

最新在线原型已连接 RPC 输入、冻结模型、实际发布时间和 finalized 到期评分，见 [在线监测说明](docs/online_forecasting/README.md)。真实结果须等待目标到期；仍需足量前瞻样本和长期运行验证。没有自动再训练或自动交易。

## 7. 系统需要实现哪些模块？

下表对应现有实现与剩余交付；当前实际 MCP 工具名见第 0 节，不将设计中的接口当作已经存在的命令：

| 模块 | 当前实现 | 剩余验收产物 |
| --- | --- | --- |
| 数据采集与校验 | `rpc.py`、`live_data.py`、历史审计 | 长期采集、恢复命令、完整性报告、独立核验记录 |
| ABI 解码与存储 | 原始 NDJSON、历史/实时金额解码、研究价格解码与 CSV | 统一事件表和字段字典、分区与版本管理 |
| 指标工具 | 日指标、时段比较、最大交易、实时指标；固定研究小时特征 | 按研究需求扩展方向、金额分布及流动性查询 |
| 研究工具 | 原十天案例、七题扩展；81 天冻结预测/区间/消融、收益信号和历史回放 | 新时段稳健性、区间改进、候选风险规则及真实执行研究 |
| 研究 Agent | Harness、LLM API、skill、MCP、memory、CLI | 正式题集与异常场景验收；图形界面不作为首版必要条件 |
| 证据与报告校验 | 报告 JSON/Markdown、工具事实匹配、文件哈希 | 正文事实覆盖与无依据解释的人工作业标准或辅助检查 |
| 评测与复现 | 126 项工程测试、11 道既有工具题；新增 12 题受控 LLM 对照、独立 SQLite 参考和可分享结果包 | 队友独立人工复核、未见研究题、完整生产流程及匹配计算预算的对照 |
| 存证演示 | 研究 manifest 和本地哈希 | 测试网合约/交易、链 ID、核验命令和篡改检测演示 |

工具返回值建议统一包含 `status`、`value`、`unit`、`period_utc`、`definition`、`parameters`、`source_refs`、`warnings`。缺数据、零分母或超出覆盖范围时返回明确状态；agent 根据工具结果说明限制。

LLM 负责问题理解、研究规划与解释；金额、排序、收益、统计检验和哈希交给代码。完整报告建议固定为：**结论 → 关键指标 → 证据与方法 → 假设/解释 → 策略研究建议 → 局限和下一步**。

## 8. 怎样验证 agent 真正有用？

### 8.1 研究质量与回答质量分别评估

当前验证分为四层，不能互相替代：

| 层次 | 已有记录 | 可以支持的结论 | 不能据此声称 |
| --- | --- | --- | --- |
| 工程正确性 | 最近一次完整检查为 70 项测试通过 | 所覆盖的边界、解码、切分、拟合和接口行为符合测试预期 | 数据已独立证实、LLM 整体准确或策略有效 |
| 工具参考值 | `evaluate` 的 11 道离线题通过 | 指定输入下的工具数值符合参考值 | 已完成有/无工具的模型比较 |
| 真实端到端运行 | 历史、实时、缺数据和研究任务；新增三道综合题，40 条结构化数值通过核验 | 模型能在这些运行中选择工具并生成可核对报告 | 所有问题都能答对，或正文每个解释均已核验 |
| 市场研究 | 十天探索性时间切分、原案例及七题扩展、预测基线与区间 | 当前样本中的关联及预测误差比较 | 新时段有效、存在因果关系、可交易盈利 |

正式实验要分别报告下面的指标：

| 维度 | 建议衡量方式 |
| --- | --- |
| 量化研究 | 假设是否明确；基线、时间划分和费用假设是否合理；结果是否包含不确定性与失败案例 |
| 数值正确性 | 逐条核对关键数值；计数精确匹配，金额按单位精度或声明的展示舍入规则匹配 |
| 证据覆盖 | 可验证事实中，具备可访问且足以支持该事实的证据的比例 |
| 无依据断言 | 把相关性说成因果、虚构资金身份、超出数据范围等断言的数量/比例 |
| 可复现性 | 固定数据、代码版本和配置后，工具数值与证据能否重算一致；不要求随机生成的文字逐字相同 |
| 效率 | 端到端耗时、工具调用次数、token 使用和成本 |

注意：一条交易哈希可以支持“这一笔 Swap 的金额”，但不能独自支持“全天成交量”。聚合结论需要快照哈希、时间/事件筛选条件、计算定义和代码版本；必要时提供事件索引清单。

### 8.2 公平的对照实验

- 基线 A：同一个模型，无计算工具，读取受控的解码输入表。
- 实验 B：同一个模型、同样问题和同样源数据，允许调用查询与计算工具。
- 实验 C：与 B 相同的工具，加一次证据自检及有界补查、修订。
- 后续可增加固定统计脚本加报告模板的基线，用来判断 agent 在灵活提问和解释方面是否有额外价值；本轮未实现这一组。

**已新增 [12 题受控试验与复现入口](docs/agent_comparison/README.md)**：每批三组、每题两次，共 72 次。题目、样本、独立 SQLite 参考、代码与评分在运行前冻结；逐次输出和失败都保留。它是小规模样本试验，不等于完整生产工具、自检模块和全量日期路由的验收。[全部批次与图表](docs/agent_comparison/results/README.md) 同时保留传输故障、严格格式扣分和解释限制。

固定模型版本、提示词、采样设置和输入范围，记录运行次数与失败情况。不要给某组更完整的数据，也不要把待求答案预先塞进某一组输入。

专用 `onchain_agent.benchmark.runner` 入口已经关闭计算基线的工具、文件执行和外部检索能力，并逐请求核对实际工具白名单。生产入口的 `--no-memory` 仅关闭旧笔记读写，**不会关闭计算工具**，不能把它当成无工具组。

完整原始日志不适合直接塞进模型上下文。受控实验可为每道题构造双方一致、能放入上下文且未预给目标答案的解码子集；全量数据的端到端能力另行评估，并明确与受控实验的区别。

后续更大规模评测可扩展为 30 道题：直接查询、派生计算、多步研究各 10 道，再增加缺数据、零分母、同额排序、单位混淆和过度因果解释的边界题。本轮先完成每类 3 题、另加 3 道故障题的 12 题 pilot。参考数值由独立计算或人工抽查确认；不能直接把 agent 自己的计算结果当作唯一参考答案。多步推断题按事实、证据和不确定性分别评分。

建议按以下协议形成正式评测记录：

1. **冻结题目与参考答案**：每题记录数据清单、允许输入、时间/单位、预期计算、应引用的证据和不应作出的推断；由另一位组员抽查或独立计算。
2. **固定两组可见信息**：使用相同问题、源数据、模型 ID、推理设置和输出要求。工具组能访问的数据不得超出对照组输入范围。两组均关闭旧研究记忆，或使用完全一致且不含待求答案的上下文。
3. **多次成对运行**：建议每题每组至少 3 次，预先确定重复次数和重试规则；记录日期、返回的模型标识、成功/超时/限流等状态。不能只保留成功或表现最好的一次。
4. **分别评分数值和解释**：结构化 claims 可自动比对；另外检查正文中未列入 claims 的数字、事实与因果/身份推断。最好由两位组员独立评分，对分歧保留裁定记录。
5. **按难度汇总**：报告各层级的准确率、证据覆盖、无依据断言、完成率和耗时分布，同时展示失败例。保留每次输出与评分；需要时按题目成对估计差异区间，避免将同一题的重复回答当成独立题目。
6. **记录效率与成本边界**：保存 LLM 使用量、工具调用数和 RPC 请求数；实际价格或使用量不可得时注明未测得，不从耗时推算费用。

受控样本试验已提供题集、评分规范、独立计算参考、每次记录、逐题评分表、汇总图表和报告。参考实现仍待队友复核，正文无依据断言也尚无独立人工评分。不能把边界代码正确率当成无幻觉率，不能把网络失败或时间格式差异包装成推理能力差异。上面更大题集、更多重复和生产流程评测仍是后续工作。

### 8.3 “链上验证”具体证明什么？

**当前只完成本地研究清单和哈希；尚无测试网存证实现或交易。** 老师原文允许将链上验证作为扩展，但 [proposal.md](proposal.md) 已列为计划交付项。

最小演示可以把原始数据哈希、指标配置/代码版本、报告哈希组织成一个确定性序列化的 manifest，再把 manifest 的哈希提交到 Ethereum 测试网。保存链 ID、合约地址、交易哈希和序列化方法，并提供本地重算后与链上记录比对的命令。

可验收的演示至少包含：

1. 固定一个研究运行及其输入、参数、代码和输出，生成待存证的清单；明确哈希算法、序列化方式和路径规则。现有 manifest 可作为基础，不能假定不同运行 ID 的整份清单哈希相同。
2. 提供可审阅的合约源码或明确的链上记录方式，以及一次实际测试网存证交易；记录提交者、链 ID、地址、交易哈希和区块。
3. 提供验证程序：重算文件与清单哈希，读取链上值并比较，返回明确通过/失败状态。
4. 在副本上修改一个文件，展示验证失败；保留原始证据包，不修改现有原始快照。
5. 把部署、提交和验证步骤写入最终复现说明。演示使用测试网，凭据通过受保护配置传入，不写入仓库或报告。

哈希存证能帮助检测存证后文件被修改，不能证明原始数据真实完整，也不能证明分析或策略正确。若只存哈希，实际计算仍在链下；要验证计算过程，还需取得数据、代码和配置并重算。第一版无需实现 ZK 证明或把研究计算全部搬上链。

## 9. 实施顺序与完成标准

### 9.1 当前交付检查表

- [x] 整理英文数据目录，保留原始日志与参考指标；当前工作区 81 天 raw 本地一致性检查通过。
- [x] 去除 processed 依赖，按查询日期直接重算 raw 指标，支持动态日期清单与完整日期区间查询。
- [x] 接通 Harness、LLM API、skill、MCP、memory 和 CLI，完成真实模型调用。
- [x] 内部预研：短窗口/自然日 RPC 采集原型与 5 分钟、一小时联调记录，不列为中期实时系统成果。
- [x] 实现终端进度与公开摘要、结构化数值/引用检查和报告保存。
- [x] 完成一个十天量化研究案例，包括时间切分、预测基线、不确定性、图表及负面结果。
- [x] 补充七个问题（四题描述、三题预测比较），保存所有结果并报告多重比较与样本不足限制。
- [x] 完成当前工程测试和历史工具参考题验证，保留端到端样例记录。
- [x] 生成本地研究证据清单、输入/代码/参数/输出哈希和复现命令。
- [x] 实现交易结构工具、证据缺口自检及最多两轮本地补查，并保存真实运行记录。
- [x] 完成 81 天数据上的冻结模型、组合特征消融、预测区间、11 月测试和四张英文图。
- [x] 接入 ETH 历史预测与成本信号，缺输入拒绝预测；测试全部观望的结果如实保留。
- [ ] 完成长历史增量采集、缓存、断点续传、统一存储与指标生产入口。
- [ ] 独立核验历史来源和选定区间完整性，并报告抽样覆盖与剩余不确定性。
- [ ] 在全新时间段检验固定研究规则，补风险规则评估及必要的方向/流动性分析。
- [x] 接入批次缓存/续传、在线窗口适配、冻结模型、实际发布时间与 finalized 到期评分的有限监测原型。
- [ ] 完成真实前瞻发布到评分的验收，并积累足量样本评估覆盖、误差、失败率和持续服务稳定性。
- [x] 实现无工具/工具/工具加自检三组受控样本试验、独立 SQLite 参考、逐次记录、分层评分及图表。
- [ ] 完成参考答案与正文的独立人工复核，扩展未见研究题、完整生产流程和匹配计算预算的对照。
- [ ] 完成 proposal 承诺的测试网存证、核验命令和篡改检测演示。
- [ ] 整理可分享的复现包、统一后的 proposal、最终报告和课堂演示材料。

交易收益回测是进一步宣称策略收益时的条件任务；自动下单、训练大模型、多链和图形界面不列为当前首版验收要求。不能以尚未实现这些扩展为由，忽略已经承诺的数据、研究与评测交付。

### 9.2 剩余任务及结束条件

下表保留剩余交付任务；按 [实施计划](docs/next_phase_plan.md) 的 A—E 推进。质量基础、自检、C/D 历史实验及 E 的有限监测原型已完成，后续重点是前瞻验收、稳定性、正式对照和链上存证。最新启动的有限任务状态见页首，不等于永久后台服务。

| 顺序 / 任务 | 需要完成的内容 | 依赖与产物 | 结束条件 |
| --- | --- | --- | --- |
| P0-A 长期数据管线 | 分区回填、增量更新、缓存、连接复用、限流退避、检查点和安全续传；统一读取新旧数据 | 基于现有 RPC 实现；产出采集/恢复入口、事件表、指标表与质量清单 | 中断后恢复无重复与覆盖丢失；缺口可见；已完成数据能重建指标；实测时间与请求预算有记录 |
| P0-B 来源核验 | 独立抽查回执、区块哈希、时间边界、元数据；对选定区间重查日志集合 | 需要独立查询来源；产出抽样计划、比较记录和差异处理结果 | 能区分已验证范围与未覆盖范围；所有发现的不一致有解释或被排除出研究输入 |
| P1-A 研究稳健性 | 第一版 81 天实验已完成；另留新时段评估稳定性及区间改进 | 新版本计划、保留时间段、预测/评分与图表 | 不在已打开的 11 月测试上反复调参；报告覆盖不足和无交易等结果 |
| P1-B 风险规则及指标补充 | 定义候选预警规则，检验误报、漏报、覆盖；按假设需要补方向与 LP 指标 | 依赖 P1-A 及所需事件/状态；产出规则说明与历史评分 | 明确可知时间、触发/失效条件和适用边界；若证据不足，明确不推荐投入使用 |
| P1-C 实时分析与预测 | 将持续采集、增量特征、冻结模型推理和到期评分连接到 Agent | 依赖 P0-A/P0-B 的合格数据与 P1-A 的模型；产出实时工具、模型版本与预测/评分记录 | 离线在线口径一致；预测先于真实结果保存；可核对截止时间和版本；测量数据年龄、延迟、误差及失败状态 |
| P2 正式 Agent 评测 | 12 题受控样本流程已交付；继续独立人工审阅、扩展未见研究题和生产流程对照 | 使用已保存的逐题输出、参考和匿名审阅卡；新增题目另行冻结 | 不隐去网络失败；能区分实质错误与格式差异；有可复核的工具/自检收益与开销结论 |
| P3 测试网存证 | 实现清单存证与链上核验，演示文件修改后核验失败 | 使用冻结的最终研究证据包；产出合约/记录代码、交易和验证命令 | 另一位组员能重算哈希、读取链上记录并复现通过/失败两种情况 |
| P4 最终提交 | 更新正式 proposal、整理结果与局限、导出共享证据包、准备演示 | 依赖上述核心交付；产出最终报告与可复现材料 | 在另一台环境按说明完成离线研究和证据核对；需要网络的部分说明凭据、时间与费用 |

P0-A 的质量诊断基础已补充；续传和独立来源核验仍需继续。自检追问及 P2 的题集可同步推进，不必等待持续采集服务全部完成。增加数据之前先确认单位、字段、质量状态和时间定义。固定主要研究后再扩展假设，防止为了正面结果无限增加实验。

### 9.3 团队分工建议

| 工作包 | 主要责任 | 对其他工作包的交付 |
| --- | --- | --- |
| 数据与指标 | 长期采集、续传、独立来源核验、事件解码、质量报告 | 版本化数据、字段字典、完整性清单、可重复的指标入口 |
| 研究与历史检验 | 冻结假设、时间切分、基线、稳健性与风险规则 | 研究计划、特征/标签定义、预测与评分、图表和结论边界 |
| Agent、评测与证据 | 工具接口、正式对照实验、报告评分、存证与演示整合 | 题集、独立参考答案协调、运行记录、评测报告、存证核验流程 |

具体负责人由团队分配。参考答案应交叉复核，不能只由同一份被测代码生成；数据问题和研究限制要传递到工具返回值与最终报告中。

### 9.4 最终交付包与演示

按 proposal 的五项交付，当前还需整理：

| 交付项 | 已有基础 | 提交前需补齐 |
| --- | --- | --- |
| 有文档的数据集 | 工作区 31 天 raw、直接计算入口及审计说明；固定十天研究 | 扩展数据范围、独立核验、字段字典、质量清单和共享位置 |
| 可运行研究 Agent | CLI、Harness/API、工具、memory、进度 | 另一台环境的安装与运行验收，明确配置与错误处理 |
| 带证据的样例报告 | 历史比较、实时观察、固定研究报告及图表 | 可分享副本及对应快照、代码/参数版本，不只引用本机忽略目录 |
| 测试网存证演示 | 本地哈希与研究 manifest | 实际交易、链上读回验证、文件修改后的失败演示 |
| 评测与局限报告 | 工程测试、工具题、探索性研究结果 | 正式模型对照、研究稳健性结果、失败案例和最终范围说明 |

中期演示按前文“中期报告口径与下一阶段计划”执行，展示历史研究并介绍实时流程设计。**最终阶段在对应功能通过验收后**，再增加实时分析与预测、到期评分、正式对照评测和测试网核验。实时网络失败时，可展示明确标记采集时间的已保存快照，并说明该环节使用历史记录；不要将其冒充现场实时结果。

交付时保留 `.env.example`、固定依赖、数据/代码/配置哈希和复现命令；排除 API key、完整含密钥 RPC URL、钱包私钥以及不需要分享的会话/记忆。另行打包所需的 `reports/` 与数据产物并记录共享位置，保持现有 Git 忽略规则。重跑允许生成新运行 ID 和不同报告文字，但在相同输入与参数下，关键计算结果应一致，证据应能重新定位。
