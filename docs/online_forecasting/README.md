# Prospective ETH research monitoring

**文档更新：2026-12-02（北京时间）。滚动模式已完成真实 RPC + LLM 端到端运行。** 默认的 `get_live_eth_forecast()` / `forecast-live` 使用 `rolling`，可在任意时刻请求最新链上截止时间之后 60 分钟的实验预测。使用 25 小时采集窗口构造前 24 小时特征；若采集期间输入超过 120 秒新鲜度限制，最多进行三轮采集/刷新，仍过旧则明确拒绝预测。返回实际覆盖、链头、finality、完整性、预测和近期交易背景。该模式复用冻结的整点模型，滚动时段的独立准确率及区间覆盖评估尚未完成。

2026-12-01 的真实运行 `20261201T134402Z-a1a22413` 采集 6,452 条事件，使用 77 次 RPC 请求、复用 695 批缓存，未记录 HTTP 429；采集约 37.862 秒，完整问答约 98.905 秒，8 条结构化数值核验通过。预测目标为 UTC `[2026-12-01 13:43:59, 14:43:59)`，实际于 13:44:48 发布：波动率约 **0.5302%**，参考区间 **0.2077%–0.8527%**，研究信号为 **observe**。这是已保存的历史验证样例，不是当前市场建议。证据见[本机报告](../../reports/20261201T134402Z-a1a22413/report.md)及同目录工具结果。

截至本次检查，本机有 2 条真实滚动记录、0 条滚动评分；原整点实验有 2 条真实记录、1 条已评分。`pending` 表示尚未保存评分，不一定表示目标尚未结束。全套 153 项测试、11 道离线工具题通过；功能成功不等于预测效果已验证。

```bash
# 默认：随时请求滚动预测（数值工具，不调用 LLM）
.venv/bin/python -m onchain_agent forecast-live
# 由 Agent 解释预测、区间、信号与依据
.venv/bin/python -m onchain_agent run '请根据最新输入给出未来60分钟ETH波动率预测、参考区间和研究信号，并简要解释依据。'
# 滚动记录与到期评分
.venv/bin/python -m onchain_agent forecast-status
.venv/bin/python -m onchain_agent score-forecasts
# 原整点实验及其历史记录
.venv/bin/python -m onchain_agent forecast-live --mode hourly
.venv/bin/python -m onchain_agent forecast-status --mode hourly
.venv/bin/python -m onchain_agent score-forecasts --mode hourly
```

滚动记录位于 `reports/online_forecasts/rolling/`；原整点记录继续位于 `reports/online_forecasts/`。MCP 工具也接受 `mode="rolling"` 或 `mode="hourly"`，默认前者。`watch-forecasts` 保留原整点调度。**下文的五分钟发布时间限制、旧联调记录和监测说明均针对原整点模式；对应示例已显式指定 `hourly`。** 滚动预测的目标从链上输入截止时刻开始，实际发布晚于该时刻，不能表述为从最终聊天回复起算的全新 60 分钟。

**2026-11-30 补充：** 为 [三项研究实验](../experiments_123/README.md) 另行采集了 UTC 11 月 21–29 日的 9 个完整日窗口，共 56,537 条事件、6,012 次 RPC 调用，复用 806 批缓存，本轮未记录 HTTP 429。数据位于 `data/live_stream/`；随后进行的是历史回放校准，没有新增“当时已发布”的前瞻预测记录。此前用于工程联调的 24、25 日排除在新增区间评分之外。

以下保留 2026-11-25 原整点实验的实现与联调记录。已将 **RPC 按需采集 → 输入检查 → 冻结模型推理 → 保存预测 → 到期取得 finalized 结果并评分** 接入程序，并提供有时长上限的监测命令。数值模型为 `eth-hourly-v1`；原测试结果保持不变。

这是整点研究监测原型，不下单。历史测试的区间覆盖不足、收益预测没有方向优势等限制继续成立。完成数据管线不代表模型已经能可靠预测或盈利。

## 1. 原整点模式首次联调记录

| 验证 | 结果 | 能说明什么 |
| --- | --- | --- |
| 真实 RPC 接口 | 返回当前 Ethereum 主网链头；链 ID、池地址、token 精度与 500 fee 检查通过 | 当前端点可访问，元数据符合模型口径 |
| 实际限流 | 未节流的连接池采集收到 HTTP 429 | 不能假定此账户完全不限流；不是仅凭慢速推测 |
| 限速后的真实窗口 | UTC `[11-24 07:00, 11-25 08:00)`，6,493 条事件；750 个批次全部完成 | 25 小时包括 24 小时特征和额外一小时价格预热，不等于训练窗口只有一天 |
| 采集开销 | 612 次 RPC 请求、复用 163 批，约 319.191 秒；该轮 HTTP 429 计数为 0 | 此次运行的观测，不是吞吐/延迟保证 |
| 同窗再次查询 | 750 批全部复用，终端约 21 秒完成 | 缓存减少重抓；仍检查链、边界与原缓存锚点 |
| 真实输入检查 | 模型输入有效，截止价格年龄 1 秒 | 可以构造该历史截止时点的特征，不等于已经及时发布预测 |
| 发布检查 | UTC 08:10:21 返回 `waiting_for_boundary` | 已错过 08:00 的五分钟发布窗口，没有倒填预测 |
| 自动监测 | UTC 08:12:07 启动，下一次尝试 UTC 09:00（北京时间 17:00） | 首个真实评分后停止，设置 145 分钟调度窗口；最新状态以记录文件为准 |

**以上验收时尚无完成评分的真实前瞻预测。** 实际结果需等目标小时结束并最终确认；不能用历史回放或模拟故障测试冒充。监测可能因 RPC、数据质量或发布时间失败，失败也保留记录。

本机证据：[真实输入检查](../../reports/development_20261125_online/real_input_check.json)、[真实窗口清单](../../data/live_stream/windows/20261125T080341Z-f584120a/manifest.json)、[监测任务状态](../../reports/online_forecasts/monitor/run.json)。这些生成文件不随 Git 自动上传。

## 2. 怎样运行

在项目根目录执行；需要 `.env` 中已有的 `ALCHEMY_RPC_URL`。数字模型无需 LLM key，使用 `run` 生成自然语言报告才调用 LLM。

```bash
# 新环境安装连接池、SOCKS 代理支持、训练及绘图依赖
.venv/bin/python -m pip install -r requirements-live.txt

# 尚无冻结模型时，先按历史研究 README 执行 train-forecast / evaluate-forecast

# 采集/复用当前整点之前 25h，尝试发布一次；不训练、不下单
.venv/bin/python -m onchain_agent forecast-live --mode hourly

# 只读已保存记录及成绩，不调用 RPC；另外保存此次状态查询的证据快照
.venv/bin/python -m onchain_agent forecast-status --mode hourly --limit 24

# 为已到期记录采集 finalized 标签并评分；未到期不读取标签
.venv/bin/python -m onchain_agent score-forecasts --mode hourly --limit 24

# 前台监测：每 30 秒检查调度，首个真实评分后停，最多 145 分钟
.venv/bin/python -m onchain_agent watch-forecasts --duration-minutes 145 --poll-seconds 30 --stop-after-scores 1

# Agent 查看已有在线记录；这个问题不启动采集
.venv/bin/python -m onchain_agent run --no-memory '请读取get_online_forecast_status，mode="hourly"，说明原整点实验哪些真实预测已发布、哪些还在等待评分；不要调用RPC，不要把历史成绩当作实时成绩。'

# Agent 尝试采集与发布；错过窗口时应解释等待状态
.venv/bin/python -m onchain_agent run --no-memory '请用get_live_eth_forecast，mode="hourly"，检查原整点实验的下一小时研究预测，说明输入截止、实际发布时间、目标时段与限制。如果未能发布，明确说明原因。'
```

`forecast-live`：成功退出码 0；等待下一边界为 2；不可用为 1。监测是当前 Python 进程中的有限调度，不安装系统守护程序。时长在调度循环间检查；正在执行的 RPC 会先完成或达到自身超时，因此退出时间可能晚于调度窗口。自己在终端启动时可用 Ctrl-C 停止，已完成批次和已发布记录保留。`monitor/run.json` 保存 PID、开始时间、上限和最终状态；不要重复启动第二个监测器。`--stop-after-scores` 指已经保存的真实评分总数，包含此前运行的记录。

## 3. 时间口径：为什么不能随时补写整点预测

模型训练口径是“UTC 整点之前 24 小时 → 整点之后一小时”。例如：

- `as_of = 09:00`：特征仅使用 `<09:00` 的事件。
- `issued_at = 09:00:40`：真正保存预测的时间，发布延迟 40 秒。
- 目标为 `[09:00, 10:00)`，不是 `[09:00:40, 10:00:40)`。
- 10:00 之后还需等待链头 finalized 覆盖目标结束，才能取得结果并评分。

允许的发布延迟固定为 **0–300 秒**。因此属于“目标尚未结束、明确记录延迟的前瞻研究”，**不能声称在目标开始之前已发布**。虽然采集时现实中可能已发生目标小时交易，模型输入会排除它们。超过窗口只预热/续传缓存，不输出该小时预测；不会在 09:30 以 09:00 名义补写记录。

第一次需要回填 25 小时，可能超过五分钟，应提前启动。后续整点复用已核对的旧区块批次，只抓缺少的批次，然后重算 25 小时特征。当前是**增量采集缓存 + 有限窗口重算**，不是每条事件到来就更新模型的流处理系统。

当前冻结收益模型输出观望具有历史依据；网络失败或错过窗口属于 `unavailable` / `waiting_for_boundary`，不是模型看空或观望。

### 实时查询的错误与状态

2026-12-01 修复了两个会叠加出现的问题：

1. **工具调用立即失败**：Harness 的 Node 网络配置会把 `::1` 和 `[::1]` 同时加入 `NO_PROXY` / `no_proxy`。当前 HTTPX 不能解析后一种裸地址写法，在建立连接池时抛出 `InvalidURL: Invalid port: ':1]'`，尚未发起 RPC。Python 客户端现在将带方括号的裸 IPv6 地址规范为无括号写法，保持相同的绕过含义和现有代理路由，无需删除 `.env` 中的 RPC key。
2. **状态说明被数值核验误拦**：实时预测失败后，Agent 查询已保存记录，取得“已发布、待评分”等计数，但只回答当前无法预测，`claims=[]`。旧规则只要看到任意数值就要求声明，导致 `Self-review draft numerical validation failed`。现仅在当前预测明确 `unavailable` / `waiting_for_boundary`、唯一数值来源是 `get_online_forecast_status` 时允许无数值报告；正常预测和交易指标继续强制数值声明，所有已声明数值仍逐项验证。

意外工具异常现在也写入本次 `tool_results.jsonl`，保留 `error_type` 和脱敏后的 `reason`，终端显示具体状态。没有有效预测的报告标记为 `analysis_status=unavailable`，不会作为成功数值研究写入 memory。零条结构化数值不代表预测成功。

运行原命令即可重试；应区分以下情况：

- `waiting_for_boundary`：工具确认错过五分钟发布窗口，已预热输入缓存，未发布新预测。
- `unavailable`：输入采集、模型检查或其他步骤失败，查看本次工具原因；不等同于看空或观望。
- `ok` 且 `forecast_complete=true`：有可报告的预测，仍需核对实际发布时间、目标时段及是否只是读取既有记录。

只根据请求时刻推算“已过发布窗口”，不能替代工具实际返回的状态。首次回填可能较慢；即使修复网络初始化，也不保证赶上当小时发布窗口。

**该次修复验证：** 当时的 144 项测试通过。使用原问题进行了真实 Harness → LLM → RPC → 报告复测：[本机运行记录](../../reports/20261201T122838Z-cb73224f/run.json)。采集 UTC `[2026-11-30 11:00, 2026-12-01 12:00)`，748/748 批次完成，共 6,358 条事件、770 次 RPC 请求、0 次 HTTP 429，采集耗时约 396.543 秒。工具于 12:35:23 UTC 返回 `waiting_for_boundary`，报告正常完成，0 条结构化数值；这验证了采集和状态报告恢复，不是新增预测或预测准确性验收。窗口完整性来自本次采集清单，当时状态工具对 LLM 暴露的元数据仍较少。最新滚动模式的验证结果见文档开头。

## 4. 采集、缓存和失败处理

新采集层独立于 `fetch_events_shareable.py`，没有修改队友的原爬虫，也没有向 `data/raw/` 写入不完整自然日。

- 使用 HTTPX Client 连接池；复用 TCP 连接可减少重复握手，见 [HTTPX 官方文档](https://www.python-httpx.org/advanced/clients/)。保留环境代理设置并安装 SOCKS 支持，不擅自绕过代理；日志隐藏带 key 的 RPC URL。
- 保持每批最多 10 个区块、4 个 worker；**单个采集客户端合计最多 2 次请求/秒**。HTTP 429 后共享至少 5 秒退避，再沿用有界重试。其他程序或账户共享请求不受本进程控制，所以仍可能限流。
- 每次最多 600 秒、10,000 次请求、100,000 条事件、128 MiB 快照；失败不发布部分预测。
- 批次按固定区块边界缓存。成功的空响应也是已完成批次；不根据事件间隔猜测漏采。
- 复用前核对原采集锚点是否仍在当前链上；锚点不一致时重抓。日志检查身份、区块/时间一致性、排序、重复、Swap ABI 与价格/tick 一致性；缺 `blockTimestamp` 时查询对应区块头。
- 完整窗口在采集后再次核对锚点。RPC 已提供的时间戳并非全部逐块独立复核；仍依赖同一提供方，不声称完成独立来源验证。
- 每个成功批次立即写缓存，窗口保存已完成范围；重启可继续使用。缓存损坏会重抓，已发布预测及其独立输入快照不会被修补或覆盖。
- 发布时检查模型的连续 24 小时输入、价格新鲜度、最低交易活动度和特征有效性；陈旧链头、模型版本不符、缺输入都阻断发布。

独立来源交叉核验、跨进程/跨应用统一配额、缓存保留策略与长期服务可靠性仍待补充。

## 5. 保存与评分

```text
data/live_stream/
  chunks/                    已成功的区块批次，可校验后复用/修复
  windows/<id>/              独立 events.ndjson 与采集 manifest
reports/online_forecasts/
  issued/<id>.json           实际发布时间、预测、输入/模型引用、策略假设
  issued/<id>.sha256         已发布记录哈希；同一时点不覆盖
  scores/<id>.json           到期后的真实值、绝对误差、区间是否覆盖
  scores/<id>.sha256         评分文件哈希
  attempts/                 未发布/失败原因，不当作成功预测
  status_snapshots/          状态查询的可核验快照
  monitor/run.json           有限监测任务的运行状态
```

评分前核对预测和输入文件哈希、实际发布时间、冻结模型及原输入锚点。未来标签只在目标小时结束后请求，并要求 `finalized` 覆盖整个窗口。输入锚点重组则 `invalidated_reorg`，不继续记有效数值成绩；标签尚未最终确认或缺价格时保留可重试状态。评分写入另外文件，不更新原预测、模型参数或校准区间。

`get_online_forecast_status` 将 `live_rpc` 与 `simulated_rpc` 分开统计，展示已发布、待评分、已评分、重组作废及已评分样本的 MAE/覆盖率。默认只看最近 24 条，最多 168 条；不能称为全部历史统计。Pending 不当成零误差。没有实盘下单，也不计算假想实时交易收益。

哈希和本地时间戳支持复查文件及工作流，**不是外部时间证明或链上存证**。

## 6. 原整点实验的工程验证与流程图

2026-11-25 原整点实验验收时，**120 项测试、11 道离线工具题通过**；最新测试结果见文档开头。该次新增验证覆盖：

- 空批次缓存、缺时间戳补查、失败续传、缓存损坏与链重组。
- 连接池限流重试、禁止重定向和凭据脱敏。
- 预测发布后不可覆盖、错过窗口不发布、未到期不抓结果、到期再评分。
- 输入重组作废、记录篡改拒绝、真实与模拟评分分离。
- 相同原始输入经过在线窗口适配与历史快照入口，模型特征完全相同。
- 监测达到真实评分数量后结束，并保存最终任务状态。

其中“发布 → 等待 → 评分”的快速测试采用**模拟 RPC 与模拟时钟**，只能验证调度/计算/失败逻辑。真实采集和输入检查另有上述记录，真实市场评分需在自然时间过去后读取，不提前宣称完成。

真实 GPT‑6.1 Sol 已调用新状态工具：用时 **80.412 秒，6 条结构化数值核验通过**，正确报告零条已发布/已评分记录、错过窗口和下一次尝试时间；没有调用 RPC，也未引用历史成绩充当实时结果。见 [Agent 报告](../../reports/20261125T081209Z-5312febf/report.md) 和 [验证清单](../../reports/development_20261125_online/checks.json)。完整测试需要 `requirements-live.txt` 中的依赖，执行 `.venv/bin/python -m unittest discover -s tests -v`。

下图展示原整点实验的流程；默认滚动模式不受其中五分钟发布窗口限制：

```mermaid
flowchart LR
    A[Ethereum RPC] --> B[Rate limit and resumable cache]
    B --> C[25h input snapshot]
    C --> D[Quality and timestamp checks]
    D --> E[Frozen hourly models]
    E --> F{Publication within 5 minutes?}
    F -- No --> G[Wait for next boundary]
    F -- Yes --> H[Immutable forecast record]
    H --> I[Wait for target end and finality]
    I --> J[Verify input anchor and score]
    J --> K[Agent report with evidence]
```

建议表述：

> We connected the frozen historical models to a rate-limited, resumable RPC pipeline and a bounded prospective monitoring loop. Forecasts retain their actual publication time, and finalized outcomes are scored later without changing the original prediction. Workflow tests are separated from real-market validation; live accuracy and profitability have not been established.
