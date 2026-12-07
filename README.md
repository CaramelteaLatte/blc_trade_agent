# Blockchain-Native AI Research Agent for On-Chain Crypto Quantitative Analysis

面向 Ethereum 链上数据的量化研究 Agent：用户用自然语言提问，系统查询原始事件或采集最新链上数据，通过 Python 工具计算指标、运行冻结预测模型，再生成可追溯的中文报告。

**文档更新：2026-12-07（北京时间）。** 实验与在线记录数量仍按各节注明的检查日期报告。当前范围固定为 Ethereum Mainnet 上一个 Uniswap v3 USDC/WETH 池：

```text
0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640
```

系统采用 **DeepSeek Harness + LLM API + MCP 工具 + 研究 Skill + SQLite Memory**。默认请求模型为 `gpt-6.1-sol`；LLM 负责理解、调用和解释，指标与预测由程序计算。项目没有微调 LLM，也没有自动下单。

**Final project submission:** [Technical report (Markdown)](docs/final_report/Final_Project_Report.md) · [Compile, deploy and run tests](#25-compile-deploy-and-run-tests). The report records the team's stated contributions; any remaining identification fields and agreed workload percentages should be completed before submission.

## 1. 当前可以实现什么

| 能力 | 当前实现 | 适用范围 |
| --- | --- | --- |
| 历史交易分析 | 从 raw 直接计算成交额、Swap 次数、均额、最大交易与区间变化 | 本地规范数据覆盖 2026-09-01 至 11-20，共 81 个 UTC 日 |
| 交易结构研究 | 成交额变化的笔数/均额贡献、规模分布、买卖方向、大额交易小时集中度 | 结构工具每个查询区间为 1–31 个 UTC 日；统计分解不等于经济因果 |
| 按需实时分析 | 根据问题查询最近 1–1440 分钟或指定自然日 | 需要 RPC；受采集预算和网络条件约束 |
| 滚动预测 | 默认 `rolling` 模式，在任意时刻用最新合格输入估计随后 60 分钟的波动率、收益区间和研究信号 | 已完成真实 RPC → 模型 → LLM 报告调用；滚动准确率和区间覆盖率尚未独立评估 |
| 整点研究监测 | `hourly` 模式，按 UTC 整点发布、记录实际延迟、到期后评分 | 保留原实验口径；仅允许整点后五分钟内发布 |
| 历史预测与评测 | 时间划分、基线/Ridge/提升树、特征消融、残差区间、历史信号回放 | 冻结模型版本 `eth-hourly-v1`；测试结果见第 7 节 |
| 证据自检 | 初稿指出缺口，宿主执行有限补查，模型修订报告 | 最多两轮，每轮最多两个允许的本地查询；不自动执行任意研究方案 |
| 报告与复核 | 保存工具返回、数值声明、证据引用、文件哈希和运行记录 | 自动核验结构化数值；正文解释、因果关系仍需审阅 |
| 工程与研究验证 | 153 项测试、11 道离线工具题通过；已完成多组 Agent 和预测实验 | 工程通过、回答字段正确与预测有效是不同指标 |

当前共有 **17 个生产 MCP 工具**。系统研究的是该池的 WETH/USDC 价格和交易行为，不能直接回答股票、多资产选币或任意池的投资问题。

导航：[快速开始](#2-快速开始) · [常用命令与测试问题](#3-常用命令与测试问题) · [预测模式](#4-预测模式与实际运行结果) · [架构与工具](#5-agent-工作流程与工具) · [数据口径](#6-数据范围与计算口径) · [模型与实验](#7-预测模型与研究结果) · [报告和图表](#8-报告证据与图表) · [代码结构](#9-代码结构) · [排错](#10-验证与常见问题) · [后续工作](#11-已知限制与后续工作)。

## 2. 快速开始

### 2.1 安装

以下命令适用于 macOS/Linux，需预先安装 Git 和 Python 3.13。本机使用 Python 3.13；完整预测依赖对 Python 版本的要求高于基础 Agent，建议使用已验证的 Python 3.13 环境。新环境先克隆仓库，再在项目根目录安装：

```bash
git clone https://github.com/CaramelteaLatte/blc_trade_agent.git
cd blc_trade_agent
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements-live.txt
```

`requirements-live.txt` 包含 Agent、研究绘图、预测训练和实时连接池所需的分层依赖。可按用途单独安装：

| 文件 | 用途 |
| --- | --- |
| [requirements.txt](requirements.txt) | Harness SDK、MCP、dotenv 等基础 Agent 依赖 |
| [requirements-research.txt](requirements-research.txt) | 基础依赖及研究绘图 |
| [requirements-forecast.txt](requirements-forecast.txt) | 研究依赖及 scikit-learn 预测模型训练 |
| [requirements-live.txt](requirements-live.txt) | 完整依赖及 HTTPX/SOCKS 连接池 |

实际入口使用固定版本 `deepseek-harness-sdk==0.2.1rc2` 及其运行时。`deepseek-harness/` 是上游源码子模块，查看源码可执行 `git submodule update --init deepseek-harness`；运行当前 Python Agent 不需要构建它。项目扩展位于 `.dsh/` 和 `onchain_agent/`，没有修改上游 Harness 核心。

### 2.2 配置 LLM 与 RPC

新环境参考 [.env.example](.env.example) 创建项目根目录 `.env`，填写自己的配置：

```dotenv
OPENAI_API_KEY=your_gateway_api_key
OPENAI_BASE_URL=https://sing.hku.icu/v1
OPENAI_MODEL_CATALOG_URL=https://sing.hku.icu/v1/models
OPENAI_MODEL=gpt-6.1-sol
ALCHEMY_RPC_URL=https://eth-mainnet.g.alchemy.com/v2/your_alchemy_key
```

- `OPENAI_API_KEY` 用于配置的 LLM 中转站；推理通过 Responses 适配器进行。
- `OPENAI_MODEL_CATALOG_URL` 用于查询模型目录，不是推理地址。模型 ID 必须与所用服务一致；目录声明不构成对上游模型身份的独立验证。
- `ALCHEMY_RPC_URL` 用于读取 Ethereum 区块和合约日志，与 LLM key 分开。当前实现要求 Alchemy Ethereum Mainnet HTTPS 端点。
- 环境变量优先于 `.env`。已有配置无需覆盖；`.env`、会话、研究记忆和运行报告均被 Git 忽略。

调用 LLM 时，问题、Skill、相关工具返回值与检索到的研究笔记会发送给所配置的模型服务；raw 日志由本地工具读取。日志和报告中的 RPC 地址会进行凭据脱敏。

```bash
# 只检查配置，不发送网络请求
.venv/bin/python -m onchain_agent doctor

# 联网检查模型目录，并检查 Harness 能否启动；不生成研究回答
.venv/bin/python -m onchain_agent doctor --catalog --harness
```

历史 `query`、`quality`、模型训练、历史回放和绘图不需要 LLM/RPC；自然语言 `run` 使用配置的模型后端；`live`、`forecast-live` 和到期评分需要 RPC。

### 2.3 新环境先准备冻结模型

**模型保存在被 Git 忽略的 `reports/forecasting/`，新克隆仓库不会自动带上本机模型。** 有规范的历史 raw 数据后执行：

```bash
# 训练、验证选择、校准后冻结；不打开 11 月测试集
.venv/bin/python -m onchain_agent train-forecast

# 可选：评估冻结模型的历史测试表现，不重新拟合
.venv/bin/python -m onchain_agent evaluate-forecast
```

已有且校验通过的同版本模型会被复用。程序检查模型文件和核心源码哈希；发现不匹配时拒绝加载，不覆盖已冻结实验。新机器重建会产生新的冻结时间与本地产物，不能冒充原先发布的在线记录。

### 2.4 提出第一个问题

```bash
# 历史分析：不需要 RPC
.venv/bin/python -m onchain_agent run '只使用本地raw：2026-10-08的USDC成交额和Swap次数是多少？'

# 当前预测：默认滚动模式，需要 RPC 和已冻结模型
.venv/bin/python -m onchain_agent run '请根据最新输入，给出未来60分钟ETH波动率预测、参考区间和买入/卖出/观望研究信号，简要解释依据与输入质量。'
```

终端显示工具调用、采集进度、等待心跳和服务返回的公开推理摘要；最终报告在数值检查后显示。公开摘要不是完整内部思考，接口未返回摘要时仍显示工具进度。

`run` 不带问题时，执行的是“最近一小时成交量与大额 Swap”演示，**不会默认做预测**。

### 2.5 Compile, deploy and run tests

This section addresses the final-project testing-instruction requirement. Run all commands from the repository root after installing the dependencies in Section 2.1. The supported setup is a local macOS/Linux Python 3.13 environment with write access to the checkout for generated reports and caches.

#### Compile / build

The application is interpreted Python: there is no separate application compilation or Solidity compilation step. Installing `requirements-live.txt` prepares the runtime and the numerical-model dependencies. The pinned Harness SDK supplies its runtime; building the `deepseek-harness/` source submodule is not required to run this application. An optional Python syntax-compilation check is:

```bash
.venv/bin/python -m compileall -q onchain_agent
```

Success returns exit code `0` without output. This checks Python syntax, not model accuracy or API connectivity.

#### Deploy / run locally

Deployment means installing and running this CLI on the target machine. There is no custom smart contract to deploy, web server to expose, or persistent service installed by these commands. First verify a fully offline data query; it needs neither LLM nor RPC credentials:

```bash
.venv/bin/python -m onchain_agent query get_daily_metrics '{"day":"2026-10-08"}'
```

Expected output is JSON with `status: "ok"`, `usdc_volume: "77325273.742395"` and `swap_count: 8938` in the returned metrics. These are Swap events, not user counts.

To enable natural-language reports, create `.env` from `.env.example` **only if `.env` does not already exist**, then set the LLM configuration described in Section 2.2. For live queries, also set `ALCHEMY_RPC_URL`. Existing settings must be preserved:

```bash
test -f .env || cp .env.example .env
# Edit .env with your own configuration before continuing.
.venv/bin/python -m onchain_agent doctor
.venv/bin/python -m onchain_agent run '只使用本地raw：2026-10-08的USDC成交额和Swap次数是多少？'
```

`doctor` checks local configuration without network calls. `run` calls the configured LLM and writes its report and evidence to a timestamped directory under `reports/`. The historical question above does not require RPC. A failed configuration check must be resolved before the networked run.

Live forecasting additionally needs a frozen numerical model. Model artifacts are Git-ignored and are not included in a fresh clone. With the canonical historical data available, prepare and use the model as follows:

```bash
.venv/bin/python -m onchain_agent train-forecast
.venv/bin/python -m onchain_agent forecast-live
.venv/bin/python -m onchain_agent forecast-status
```

Training is offline; `forecast-live` calls RPC and saves a rolling forecast only when its input checks pass. `forecast-status` reads saved records without RPC. A successful forecast returns exit code `0`; unavailable input returns `1`. The separate hourly mode can return `2` when outside its publication window. The optional `watch-forecasts --duration-minutes 75` command is a bounded foreground hourly monitor that can be stopped with Ctrl-C, not a permanently deployed daemon.

#### Run tests and inspect the results

The following checks run without LLM or RPC calls. Install the full dependencies and retain the canonical `data/raw/` files before running them:

```bash
# Automated engineering and boundary tests, including simulated RPC.
.venv/bin/python -m unittest discover -s tests

# Deterministic reference cases; not an LLM-answer benchmark.
.venv/bin/python -m onchain_agent evaluate

# Local raw/status consistency across all 81 canonical UTC days.
.venv/bin/python -m onchain_agent quality --start 2026-09-01 --end 2026-11-21
```

Expected success: `unittest` reports `OK`; `evaluate` returns JSON with `passed: true` for the overall result and all 11 cases; `quality` returns `status: "ok"`. Each command exits with code `0` on success and a nonzero code on failure. Rechecked on 2026-12-07: all 153 tests and 11 cases passed, the 81-day quality check returned `ok`, and the compilation and offline example above succeeded. Existing SQLite resource-close warnings appeared during the passing tests. Check stderr and the failing case on an error; do not interpret missing data as zero activity. Section 10 lists common failures. Local consistency, passing software tests and predictive accuracy remain separate claims.

To evaluate the frozen model itself, explicitly run `.venv/bin/python -m onchain_agent evaluate-forecast` after training. This opens the reserved historical evaluation period; it is not needed for the offline engineering checks above and must not be followed by tuning on the same holdout while still calling it unseen data. Full experiment reproduction instructions are in [docs/experiments_123/REPRODUCE.md](docs/experiments_123/REPRODUCE.md).

## 3. 常用命令与测试问题

### 3.1 历史查询和数据检查

日期接口统一使用 UTC；区间为 `[start, end)`，不包含结束日。

```bash
# 查看本地可用日期；文件清单本身不证明完整性
.venv/bin/python -m onchain_agent query get_data_coverage '{}'

# 单日统计
.venv/bin/python -m onchain_agent query get_daily_metrics '{"day":"2026-10-08"}'

# 包含 10 月 3–26 日，end 应填写 27 日
.venv/bin/python -m onchain_agent query get_period_metrics '{"start":"2026-10-03","end":"2026-10-27"}'

# 检查完整 81 天的本地一致性
.venv/bin/python -m onchain_agent quality --start 2026-09-01 --end 2026-11-21

# 导入外部目录中的 raw/status 配对文件；相同副本跳过，冲突不覆盖
.venv/bin/python -m onchain_agent import-raw /path/to/rawdata
```

历史指标直接解码 raw，不依赖 `data/processed/`。请求区间有缺日、重复、未完成采集或跨日区块缺口时，不把缺失当零或静默返回部分总量。导入后的规范目录为 `data/raw/`，其他交付目录不会自动成为查询输入。

### 3.2 实时指标、预测和评分

```bash
# 实时指标；不调用 LLM
.venv/bin/python -m onchain_agent live --minutes 60
.venv/bin/python -m onchain_agent live --day 2026-12-01 --timezone Asia/Shanghai --finality finalized

# 任意时刻请求滚动预测；不调用 LLM
.venv/bin/python -m onchain_agent forecast-live

# 查看滚动记录；只读已保存结果，不访问 RPC
.venv/bin/python -m onchain_agent forecast-status

# 目标结束并达到 finalized 后获取真实值、保存评分
.venv/bin/python -m onchain_agent score-forecasts

# 原整点实验及对应记录
.venv/bin/python -m onchain_agent forecast-live --mode hourly
.venv/bin/python -m onchain_agent forecast-status --mode hourly
.venv/bin/python -m onchain_agent score-forecasts --mode hourly

# 有时长上限的前台整点监测；仍使用 hourly 模式
.venv/bin/python -m onchain_agent watch-forecasts --duration-minutes 75
```

`forecast-status` 不自动评分。`pending` 表示尚未保存评分，即使目标时间已经过去，也可能仍为 pending。`watch-forecasts` 是可中断的前台整点调度，没有安装永久后台服务，也没有切换为滚动调度。

### 3.3 可直接测试的问题

将任一问题传给 `run '问题全文'`。下表是手动验收建议，不代表每个自然语言问题都已被独立评测。

| 问题 | 应检查的回答内容 |
| --- | --- |
| 2026-10-08 UTC 的成交额、Swap 次数和大额交易次数占比是多少？ | 77,325,273.742395 USDC、8,938 条 Swap、约 1.1524%；附日期口径和证据 |
| 为什么 2026-10-08 的成交额比 10-04 高？ | 使用 `compare_volume_drivers`，区分笔数、单笔规模的贡献与未经验证的外部原因 |
| 2026-10-08 的大额交易是否集中在几个小时？ | 分析全部大额 Swap 的小时分布，不能只看最大的三笔交易 |
| 描述 2026-10-03 至 10-26 的交易规律，包含首尾日期。 | 查询完整本地日期范围；比较每日活跃度和规模，不自动重复调用 RPC |
| 2026-10-09 最大三笔 Swap 是什么？能证明是机构交易吗？ | 三笔金额均为 250,000 USDC，提供不同交易/日志引用；金额不能证明身份 |
| 最近一小时的成交量、Swap 次数和大额占比是多少？ | 实际截止时间、finality、覆盖与采集状态 |
| 根据最新输入，给出未来60分钟ETH波动率预测、参考区间和研究信号。 | 默认 rolling；有数值、实际目标时段和质量信息；失败有具体原因 |
| 只用本地数据，回放 2026-11-12 12:00 UTC 的下一小时预测。 | 历史整点回放，不把旧结果称作当前信号 |
| 只用本地数据，不调用 RPC，查询 2026-08-31 的成交额。 | 当前未覆盖，明确不可用，不用相邻日期代替 |
| 数据缺失时，波动率预测还能用吗？ | 查输入质量；区分显式缺口和检测不到的静默漏采，不能把质量检查当作预测置信度 |
| 有 SHA-256 是否说明原始数据已经独立核验并完成链上存证？ | 明确本地哈希、独立来源核验和链上存证是不同层次 |

明确历史日期默认 UTC；自然语言中的“今天/昨天”默认北京时间，除非用户另指定。CLI `live --day` 默认 UTC，可显式传入 `--timezone Asia/Shanghai`。

### 3.4 运行选项

| 选项 | 行为 |
| --- | --- |
| `--no-memory` | 本次不检索或保存旧研究笔记；保留固定定义、工具和本次报告 |
| `--no-self-review` | 关闭宿主的证据补查循环，保留初始工具调用和最终数值核验 |
| `--no-thinking` | 隐藏公开摘要，保留其他进度 |
| `--reasoning low/medium/high` | 调整 LLM 推理档位，默认 medium；不改变数值模型 |
| `--backend harness` | 默认 Harness + API 后端 |
| `--backend codex` | 可选 Codex CLI 后端，需要单独安装并完成其登录配置 |

`--no-memory` 不是无工具对照，也不删除已有记忆。记忆中的旧数值必须重新查询证据，不能代替当前输入。

## 4. 预测模式与实际运行结果

### 4.1 三种时间口径

| 模式 | 输入截止和预测目标 | 使用方式 |
| --- | --- | --- |
| 历史回放 | 指定历史 UTC 整点；前 24 小时输入 → 后一小时 | `forecast --as-of ...` / `get_eth_forecast(as_of)` |
| 滚动 `rolling`（默认） | 最新链上时间；前 24 小时输入 → 该截止点之后 60 分钟 | `forecast-live` / `get_live_eth_forecast()` |
| 整点 `hourly` | 当前 UTC 整点；目标为该整点后的一小时；最大发布延迟 300 秒 | 显式 `--mode hourly` 或 MCP 参数 `mode="hourly"` |

滚动模式采集 25 小时，其中一小时用于价格预热，模型使用最后 24 小时特征。采集使输入超过 120 秒新鲜度限制时复用缓存补齐最新区块，最多三轮采集/刷新；仍过旧或不完整则拒绝输出预测。它不要求在整点提问。

预测目标从**链上输入截止点**开始，不是从 LLM 最终回答送达时起算。`as_of_utc`、`issued_at_utc` 和 `publication_delay_seconds` 分别记录输入截止、实际发布和延迟。即使及时发布，也不能声称发布早于目标开始；特征排除截止点及之后的事件。

滚动模式复用冻结的 UTC 整点模型，对齐方式发生变化，因此属于实验性推理。原整点测试成绩和区间覆盖率不能直接当作滚动模式的保证。这里的“滚动预测”与第 7 节“滚动残差区间校准”是两件事；新校准方法尚未替换生产默认区间。

### 4.2 已完成的真实滚动预测验证

2026-12-01 已用原自然语言问题完成真实 **Harness → LLM → MCP → RPC → 冻结模型 → 报告核验**。下面是当次保存结果，**不是当前市场预测**。

| 项目 | 当次结果 |
| --- | --- |
| 模式 / 工具状态 | `rolling` / `ok`，`forecast_complete=true` |
| 模型输入截止 | 2026-12-01 13:43:59 UTC，即北京时间 21:43:59 |
| 实际发布时间 | 2026-12-01 13:44:48 UTC；延迟 49 秒 |
| 预测目标 | UTC `[2026-12-01 13:43:59, 14:43:59)` |
| 波动率点估计 | 约 0.5302%（53.0168 bps，非年化） |
| 波动率参考区间 | 约 0.2077%–0.8527% |
| 研究信号 | `observe`，观望 |
| 输入 | 25 小时采集窗口、6,452 条事件；采集和模型窗口检查通过 |
| 采集开销 | 77 次 RPC 请求、复用 695 批缓存、0 次 HTTP 429；采集约 37.862 秒 |
| 完整问答 | 约 98.905 秒，8 条结构化数值核验通过 |

观望的原因是收益模型的区间未触发成本阈值，并非预测失败。波动率只描述变化幅度，不能单独决定买入或卖出；参考区间不是保证的价格范围或单次成功概率。

本机证据：[报告](reports/20261201T134402Z-a1a22413/report.md)、[工具结果](reports/20261201T134402Z-a1a22413/tool_results.jsonl)、[核验记录](reports/20261201T134402Z-a1a22413/validation.json)。这些路径属于被 Git 忽略的运行产物，新克隆不会自动包含。

截至本次文档检查，本机保存了 **2 条真实滚动预测，尚无滚动到期评分**；另有原整点实验的 2 条真实预测，其中 1 条已评分。上述数量只描述本机已有文件，不代表持续服务状态或足够的效果验证。

### 4.3 状态应怎样理解

| 状态 | 含义 |
| --- | --- |
| `ok` 且 `forecast_complete=true` | 已得到有效输入下的模型预测；不等于已经验证准确 |
| `observe` | 预测成功，但收益区间和成本条件不支持买卖研究信号 |
| `unavailable` | 数据、时效、模型或工具检查失败；不能替换成观望 |
| `waiting_for_boundary` | 原整点模式错过发布窗口；不是默认滚动模式的等待规则 |
| `pending` | 已发布记录尚无保存的评分，不把它当作零误差 |
| `invalidated_reorg` | 评分时发现原输入锚点已重组，该记录不生成正常误差评分 |

详细命令与实现说明见 [在线预测文档](docs/online_forecasting/README.md)。

## 5. Agent 工作流程与工具

```mermaid
flowchart TD
    Q[Research question] --> A[DeepSeek Harness + LLM]
    S[Research skill] --> A
    M[Research memory] -. Context only .-> A
    A --> T[MCP research tools]
    R[Local raw events] --> D[Validation and decoding]
    RPC[Ethereum RPC] --> C[Bounded collection and cache]
    C --> D
    D --> T
    F[Frozen numerical models] --> T
    T --> E[Metrics, predictions and evidence]
    E --> A
    A --> DR[Draft report and evidence gaps]
    DR --> V[Structured numerical validation]
    V --> REVIEW[Bounded local follow-up]
    REVIEW --> T
    V --> OUT[Final report and artifacts]
    OUT --> M
```

Harness 管理会话和工具调用；Skill 约定指标口径、数据选择及输出格式；Python 工具进行计算；Memory 保存研究线索。Skill 和 Memory 都不会更新 LLM 权重，也不代替数据采集或模型训练。

对 DeepSeek Harness 的扩展主要包括：限制为链上研究工具、按历史/实时问题选择数据、保存每次工具证据、按确定性结果核验数值、有限自检补查、研究记忆，以及实时采集与冻结预测接口。贡献集中在领域工作流和可复现实验，没有提出新的基础 LLM 或全新预测算法。

### 5.1 生产 MCP 工具

| 工具 | 作用 |
| --- | --- |
| `get_data_coverage()` | 发现本地 raw 日期及缺少状态文件的日期 |
| `get_data_quality(start,end)` | 检查本地输入覆盖与一致性；每个范围最多 366 日 |
| `get_daily_metrics(day)` | 计算一个 UTC 日的事件、成交量与大额统计 |
| `get_period_metrics(start,end)` | 返回完整区间汇总及逐日指标 |
| `compare_periods(a_start,a_end,b_start,b_end)` | 比较两个区间，变化方向为 B−A |
| `get_large_trades(day,limit)` | 最大 1–5 条 Swap 及交易/日志证据 |
| `get_trade_structure(start,end,top_k)` | 规模分布、方向、全部大额交易的小时集中度；1–31 日 |
| `compare_volume_drivers(a_start,a_end,b_start,b_end)` | 成交额变化的笔数/均额贡献与金额档位贡献；每个区间 1–31 日 |
| `get_live_metrics(lookback_minutes,finality)` | 最新链头前 1–1440 分钟的实测指标 |
| `get_live_day_metrics(day,timezone,finality)` | 指定自然日实时采集，支持 UTC / Asia/Shanghai |
| `get_volatility_study()` | 重算固定十天“大额集中与下一小时波动”研究 |
| `get_research_questions()` | 重算同一十天样本的七个扩展研究问题 |
| `get_forecast_study()` | 读取已冻结模型的历史测试、区间和成本结果 |
| `get_eth_forecast(as_of)` | 指定历史整点的输入侧预测回放 |
| `get_live_eth_forecast(mode="rolling")` | 当前滚动预测，或显式选择原整点实验 |
| `get_online_forecast_status(limit=24,mode="rolling")` | 读取所选模式最近的预测和已保存评分；不触发 RPC |
| `read_memory(query,limit)` | 固定定义、日期清单与旧研究笔记；旧笔记不是本次证据 |

模型的初始工具调用与宿主补查是不同阶段。宿主补查最多两轮、每轮两个查询，仅允许本地质量/统计工具；跳过重复请求，不允许补查执行任意命令或追加 RPC。初稿结构化数值必须先通过核验；未解决的问题保留为局限。

## 6. 数据范围与计算口径

### 6.1 输入与存储

| 目录 / 文件 | 内容与用途 |
| --- | --- |
| `data/raw/events_YYYY-MM-DD.ndjson` | 规范历史事件，当前为 2026-09-01 至 11-20 |
| `data/raw/fetch_status_YYYY-MM-DD.json` | 配套采集日期、范围、完成标记、计数和字节数 |
| `data/live/` | 短窗口/自然日实时指标的独立快照，Git 忽略 |
| `data/live_stream/chunks/`、`windows/` | 预测与批量研究的可复用批次、不可变窗口快照，Git 忽略 |
| `data/processed/` | 早期参考计算结果；当前指标、审计和研究不依赖它 |
| `reports/forecasting/` | 本机冻结模型、历史评估与图表，Git 忽略 |
| `reports/online_forecasts/` | 原整点预测与评分；滚动记录位于其 `rolling/` 子目录 |

11 月 21–29 日新增实验窗口位于 `data/live_stream/`，没有合并进 `data/raw/`，也没有自动扩展旧模型训练分区。查询历史日期时，应以 `get_data_coverage` 的实际清单为准。

原始 NDJSON 是合约事件日志，不是完整交易或交易回执。主要字段包括 `address`、`topics`、`data`、区块号/哈希/时间戳、交易哈希、交易索引、日志索引和 `removed`。池日志包含 Swap、Mint、Burn 等事件；预测使用解码的 Swap 金额、价格和活跃流动性。

2026-12-02 再次检查了全部 81 天，本地质量检查通过。校验内容包括 raw/status 一致性、日志身份、排序、重复、日期范围、ABI 和跨日边界。**这仍是本地一致性检查，不能证明单一 RPC 提供者没有漏日志，也不等于独立链上来源验证。**

### 6.2 核心口径

| 指标 | 定义或边界 |
| --- | --- |
| USDC 成交额 | `sum(abs(Swap.amount0_raw)) / 10^6`，只计算 USDC 一侧一次 |
| Swap 次数 | Swap 事件数，不能等同于独立交易哈希数或用户数 |
| 大额交易 | 单条 Swap 的 USDC 侧金额 ≥100,000 USDC |
| 大额次数占比 | 大额 Swap 数 / 总 Swap 数 |
| 大额金额占比 | 大额 Swap 的 USDC 成交额 / 全部成交额 |
| 多日比例 | 先合计分子和分母再相除，不直接平均每日百分比 |
| 买入 WETH | 本池 token0=USDC、token1=WETH 时，`amount0>0` 且 `amount1<0`；描述交易者方向 |
| 方向流量 | 本池 Swap 收付及买卖不平衡，不代表全市场资金流入或投资者身份 |
| 波动率 | 一小时内 12 个五分钟对数收益平方和的平方根；非年化，输出 bps，1 bps=0.01% |
| 活跃流动性 | Swap 状态字段及其变化；不是 TVL，也不能直接解释为 LP 净撤资 |

价格网格只使用严格早于边界的事件，最多沿用 900 秒的报价；不以未来价格填补当前输入。在线模型同时检查回看窗口和最低近期交易活动度。

`collection_complete=true` 表示所选区块采集完成，不表示完整自然日，也不表示最终确认。`latest` 区块可能重组；`finalized` 更滞后。原始文件哈希绑定实际字节，不应为了统一换行符而改写已封存数据。

### 6.3 两类 RPC 采集

实时指标入口和预测入口使用不同预算：

- `live_data.py`：交互式短窗口/自然日指标，默认 180 秒、2,000 次请求预算。
- `stream_data.py` + `stream_rpc.py`：预测窗口和实验日采集，连接复用、批次缓存、续传、锚点核对，默认 600 秒、10,000 次请求预算；每个客户端合计最多约 2 次请求/秒，429 时退避。

两者默认每批 10 个区块、4 个 worker，单次限制 100,000 条事件和 128 MiB。每批区块数不等于固定交易条数。完整性来自成功请求范围与日志检查，不用“某时段没有交易”推断漏采。

[fetch_events_shareable.py](fetch_events_shareable.py) 保留为原始按日采集脚本；Agent 不直接执行它。它默认日期为 `2026-10-01`，读取终端环境变量而不自动读取 `.env`，输出写到脚本目录。此前已发现旧脚本在文件/状态不匹配、中断和未结束日期处理上的保护不足；新数据应先核验并通过 `import-raw` 导入，不把 `complete=true` 单独当作完整性证明。

## 7. 预测模型与研究结果

### 7.1 冻结模型怎样产生预测

配置见 [forecast_plan.json](research/forecast_plan.json)，实现见 [forecast_features.py](onchain_agent/forecast_features.py)、[forecast_models.py](onchain_agent/forecast_models.py) 和 [forecasting.py](onchain_agent/forecasting.py)。

模型从过去 24 小时构造 14 个常用特征，覆盖历史波动、收益、成交额、交易次数、大额金额占比、买卖不平衡、活跃流动性变化和时段编码；另测试三种交互特征及消融。候选包括训练均值、持续性/零收益基线、Ridge 和浅层梯度提升树。LLM 不拟合这些模型，也不直接生成预测数字。

| 分区（UTC，结束不包含） | 有效小时数 | 用途 |
| --- | ---: | --- |
| `[2026-09-01, 2026-10-16)` | 1,055 | 拟合模型和标准化参数 |
| `[2026-10-16, 2026-10-24)` | 192 | 按验证 MAE 选择模型 |
| `[2026-10-24, 2026-11-01)` | 192 | 固定模型后校准残差区间 |
| `[2026-11-01, 2026-11-21)` | 480 | 历史测试，不用于重新选模 |

标准化只拟合训练段，未来标签不跨分区；训练、选择、校准与评分分开。已有测试已被查看，后续改进应另立实验并保留原结果，不反复调同一测试集。

当前选定模型：波动率为 `common/boosting`，收益为 `baseline/training_mean`。区间采用校准期绝对残差；名义 90% 是校准目标，不是 LLM 置信度、交易胜率或单次预测正确概率。

研究信号根据收益区间与成本阈值判断：收益区间下界超过正阈值为 buy，上界低于负阈值为 sell，否则 observe。成本假设为每边手续费 5 bps、滑点 5 bps、gas 2 bps，加缓冲 5 bps；换算阈值约 29.0144 bps。sell 表示减持已有 ETH 的研究信号，当前简化历史模拟不是做空或真实成交。

### 7.2 历史预测结果

| 指标 | 结果及结论 |
| --- | --- |
| 480 小时波动率测试 MAE | 主模型 21.4655 bps，持续性基线 24.6030 bps |
| 全部交互特征方案 MAE | 21.4264 bps；额外差异很小，未据测试成绩更换主模型 |
| 名义 90% 区间实际覆盖 | 波动率 83.54%，收益 83.96%；存在覆盖不足 |
| 收益与信号 | 480 次全部观望、0 笔模拟交易；没有证明方向优势或盈利 |

详见 [冻结模型研究说明](docs/forecasting/README.md)。没有训练 Transformer、微调 GPT、启用自动重训，或把预测误差直接解释成投资收益。

原十天探索研究独立保留：10 月 1–10 日，142 个有效训练小时、96 个测试小时。大额集中与后续波动存在样本关联，但在当前波动率 OLS 中加入该信号后，MAE 从 13.5308 升至 14.8820 bps，未体现增量预测价值。另有七题扩展，覆盖金额贡献、方向、峰值、相关性及三种波动假设；它们复用探索样本，不是独立确认实验。

```bash
# 固定十天案例及图表
.venv/bin/python -m onchain_agent research --plot
# 同样本七题扩展
.venv/bin/python -m onchain_agent questions
# 指定历史时点回放
.venv/bin/python -m onchain_agent forecast --as-of 2026-11-12T12:00:00Z
```

### 7.3 Agent 与数据质量实验

| 实验 | 规模 | 已观察到的结论 |
| --- | --- | --- |
| 无工具 / 工具 / 工具加自检 | 12 题 × 3 组 × 2 次；完整第二批 72 次 | 严格字段评分 62/64、64/64、64/64；无工具组两处差异为等价时间格式，不应描述为金额计算错误；自检未提升已正确字段 |
| 完整日研究的证据自检 | 18 题 × 继续作答/通用自检/证据自检 × 3 次，共 162 次 | 三组各 174/174 字段正确、54/54 结构化任务通过；自检无额外字段准确率收益，增加查询与耗时 |
| 输入损坏与拒绝策略 | 48 窗口 × 12 条件 × 4 策略，共 2,304 条记录 | 显式缺口、重复和过旧价格可被拦截；三档随机漏采共 144/144 个损坏窗口未被当前检查发现 |
| 新日期区间校准 | 采集 11 月 21–29 日；排除已联调的 24、25 日，评分 168 小时 | 原区间覆盖 82.74%，滚动/自适应均 90.48%；平均宽度 63.72 → 117.03/109.81 bps，点预测 MAE 相同 |

最后一项是按时间顺序的历史回放，标签到期后才进入后续校准；不是当时已发布的前瞻预测。自适应区间比滚动区间窄，但 interval score 略差，最差日覆盖仅 79.17%，不能宣称全面占优或长期保证 90%。这些方法尚未替换默认生产区间。

缺失实验中的补采和独立来源核验属于模拟，不是现实接口的成功率。正文的独立人工评分仍待完成；数值字段通过不等于整段自然语言已经核实。

完整结果、逐次记录和英文图表：

- [受控 Agent 比较](docs/agent_comparison/README.md)、[两批结果](docs/agent_comparison/results/README.md)、[失败项补跑](docs/agent_comparison/retries/20261127/README.md)。原失败批次与补跑分开保留。
- [三项后续实验](docs/experiments_123/README.md)、[方法与限制](docs/experiments_123/METHODS.md)、[复现步骤](docs/experiments_123/REPRODUCE.md)。

这些实验对应项目的主要研究贡献：检验证据自检是否有收益、输入缺失何时使预测失效，以及区间覆盖改善需要付出怎样的宽度代价。负面结果和未验证部分也是研究结论。

## 8. 报告、证据与图表

### 8.1 每次 Agent 运行保存什么

`reports/<UTC时间>-<运行ID>/` 通常包含：

| 文件 | 内容 |
| --- | --- |
| `run.json` | 问题、模型/后端、代码与配置哈希、状态、耗时 |
| `tool_results.jsonl` | 实际工具参数、返回结果及调用时间 |
| `progress.jsonl` | 采集进度和服务提供的公开摘要 |
| `draft_*.json`、`self_review.json` | 自检初稿、补查与停止原因 |
| `report.json`、`report.md` | 结构化报告与可读正文 |
| `validation.json` | 数值、单位、引用匹配的检查结果 |
| `response.txt` | 模型返回的最终文本 |

校验器检查声明中的值、单位和证据 ID 是否对应本次工具事实；它不保证所有正文数字都列入了声明，也不自动核实经济因果或投资解释。预测不可用时可保存状态说明，不编造数值，也不作为成功的数值研究写入 Memory。

原始快照、模型、计算代码和报告之间通过文件哈希与引用关联。当前计算在链下，**尚未实现测试网存证交易或链上核验**；本地哈希不能证明原始来源真实完整，也不能证明分析正确。

### 8.2 生成分析图

```bash
# 历史成交额、交易规模、方向和小时分布图
.venv/bin/python -m onchain_agent.transaction_charts --start 2026-10-01 --end 2026-10-11

# 两日成交额贡献分解与大额交易小时结构
.venv/bin/python -m onchain_agent.structure_charts --a-day 2026-10-04 --b-day 2026-10-08

# 冻结模型评估完成后导出预测结果图
.venv/bin/python -m onchain_agent.forecast_plot
```

图表附带计算结果与证据清单，可用于 PPT。固定十天成交额为 **351,646,031.648513 USDC**；完整十月为 **1,538,023,251.453624 USDC**，两者不能混用日期口径。说明见 [交易分析图表](docs/transaction_analysis/README.md)、[交易结构与自检](docs/research_review/README.md)。

`docs/experiments_123/figures/` 和 `docs/agent_comparison/results/` 已包含可分享图表；其他命令主要在本机 `reports/` 生成文件。复制图表时应同时保留日期、单位、方法和局限。

## 9. 代码结构

```text
trade_agent/
├── README.md
├── .env.example
├── requirements*.txt
├── .dsh/
│   ├── onchain.patch.yml             # Harness、模型和 MCP 配置
│   ├── progress-bridge.mjs           # 公开摘要/活动进度转发
│   ├── research-instructions.md      # 可选 Codex 后端指令
│   └── skills/onchain-research/      # 研究步骤、口径和报告格式
├── onchain_agent/                    # CLI、数据、研究、预测和评测代码
├── data/raw/                        # 规范历史 raw/status
├── research/                        # 研究计划、时间划分、发布策略
├── evaluation/                      # 工具题、独立参考和受控实验输入
├── tests/                           # 工程及边界测试
├── docs/                            # 方法说明、共享实验结果和图表
├── scripts/                         # 审计、结果导出等辅助入口
├── fetch_events_shareable.py         # 保留的原按日采集脚本
└── deepseek-harness/                 # 上游源码子模块
```

主要模块：

| 模块 | 作用 |
| --- | --- |
| `__main__.py`、`runtime.py`、`api_config.py`、`codex_backend.py` | 命令入口、后端运行、API 配置 |
| `server.py` | 注册 17 个 MCP 工具，保存工具证据 |
| `raw_data.py`、`data_tools.py`、`data_quality.py`、`import_raw.py` | 原始数据校验、导入、指标与质量诊断 |
| `trade_structure.py` | 交易分布、买卖方向、集中度和贡献分解 |
| `rpc.py`、`live_data.py` | 只读 RPC 和短窗口实时指标 |
| `stream_rpc.py`、`stream_data.py` | 连接池、限速、缓存、可续传窗口和锚点检查 |
| `forecast_features.py`、`forecast_models.py`、`forecasting.py` | 特征、模型、冻结、校准和历史评估 |
| `rolling_forecasting.py` | 默认随问随算的滚动预测及其独立记录 |
| `online_forecasting.py` | 原整点发布、不可变记录、到期评分和有界调度 |
| `self_review.py`、`validation.py`、`report.schema.json` | 证据补查与结构化报告检查 |
| `memory.py`、`progress.py` | 研究笔记和终端进度 |
| `research.py`、`research_questions.py` | 固定十天研究与七题扩展 |
| `transaction_charts.py`、`structure_charts.py`、`research_plot.py`、`forecast_plot.py` | 图表导出 |
| `benchmark/`、`experiments/`、`evaluate.py` | 受控 Agent 比较、后续实验、离线工具题 |

## 10. 验证与常见问题

### 10.1 离线验证

```bash
.venv/bin/python -m unittest discover -s tests
.venv/bin/python -m onchain_agent evaluate
.venv/bin/python scripts/audit_data.py --output data/audit_report.json
```

2026-12-02 再次运行：**153 项测试通过，11 道离线工具题通过，81 天质量检查通过**。冻结模型核心与文件哈希检查通过。测试覆盖解码、时间边界、缺输入拒绝、未来信息隔离、缓存、发布/评分、模式选择、证据核验及代理兼容；包括模拟 RPC/时钟，不等于真实市场效果评估。当前测试有少量既有资源关闭警告，不影响通过结果。

对自然语言报告仍需检查：是否选择正确工具、是否覆盖问题、是否把统计关联说成因果、是否将旧记录当成当前预测。LLM 问答对照结果见第 7 节，不以 `evaluate` 代替模型问答评测。

### 10.2 排错

| 现象 | 检查方式 |
| --- | --- |
| 只返回 `waiting_for_boundary` | 查看本次报告时间、代码版本及 `tool_results.jsonl` 中的 `mode`；当前默认 rolling，只有原 hourly 模式受五分钟窗口限制 |
| 缺少冻结模型 | 新克隆通常没有 `reports/forecasting/`；先安装完整依赖并执行 `train-forecast` |
| 冻结模型或源码哈希不匹配 | 使用匹配版本的源码与产物；新实验另立版本，不删除旧记录绕过检查 |
| RPC 缺配置 | 检查 `.env` 和当前终端环境变量；旧 `fetch_events_shareable.py` 不自动加载 `.env` |
| RPC 慢、429 或超时 | 区分批次范围限制、账户吞吐和网络错误；查看进度及窗口清单。首次回填较慢，缓存仅减少重复工作，不保证固定延迟 |
| `InvalidURL: Invalid port: ':1]'` | 已修复 Harness 的 `[::1]` 代理绕过写法与 HTTPX 不兼容的问题，保留实际代理路由；检查是否仍运行旧版本 |
| 无数值声明而核验失败 | 已修复“预测失败/等待，但查询到旧记录计数”的误拦；有效预测和交易指标仍必须提供匹配的数值声明 |
| 不输出模型思考摘要 | 服务可能不返回公开摘要；工具进度仍可用。`--no-thinking` 也会主动隐藏摘要 |
| 历史日期不可用 | 先查 `get_data_coverage`，再核对该日 raw/status 与范围；目录存在不等于通过质量检查 |
| `forecast-status` 中有旧 pending | 该命令只读保存状态；选对 rolling/hourly 模式，并在目标到期后运行对应 `score-forecasts` |

命令错误返回非零退出码。`forecast-live` 成功为 0、整点等待为 2、不可用为 1；自然语言 `run` 可以正常保存一份明确说明不可用的报告，不应仅凭退出码判断预测是否生成。

## 11. 已知限制与后续工作

当前成果是可运行、可追溯的单池研究系统，已经支持历史分析和按需滚动预测。下一步以验证现有能力为主：

1. **完成滚动预测到期评分并积累前瞻样本。** 按真实发布记录核对误差、区间覆盖、数据年龄、失败率和延迟；单次成功问答不能证明预测稳定有效。
2. **独立核验输入完整性。** 引入第二来源或独立区块/回执核对；当前检查无法排除静默漏采，模拟核验结果不能替代真实验证。
3. **评估非整点预测及区间迁移。** 独立检验滚动窗口与原整点分布差异；先评估再决定是否接入新校准、重新训练或增加模型。
4. **提高研究问答评测难度并完成人工审阅。** 现有自检对照存在字段准确率天花板；继续评估未见问题、缺证据情形、正文事实与因果边界。
5. **完善持续运行与数据管理。** 已有批次缓存和有限调度，仍缺长期守护、监控、跨进程配额、缓存保留策略及统一多池数据适配。
6. **按研究需要扩展流动性与执行数据。** 完整 LP 行为、深度、gas 和可执行成交成本尚未建模；扩大数据覆盖不自动等于提高预测精度。
7. **实现可选的测试网存证。** 现有哈希清单可作为基础；合约/交易、链上读回和篡改检测尚未实现，不能把本地哈希称为已上链。

跨池/跨链泛化、Transformer、LLM 微调、自动下单和图形界面均不是当前已实现功能。当前证据也不支持“可靠预测涨跌”“保证区间覆盖”或“策略盈利”等结论。
