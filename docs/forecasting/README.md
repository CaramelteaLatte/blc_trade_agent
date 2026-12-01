# ETH forecasting: frozen models, uncertainty and research signals

**2026-11-30 后续实验：** 点预测模型保持冻结，已在新采集日期完成 [滚动/自适应区间比较](../experiments_123/README.md)。7 个评分日、168 小时中，原区间覆盖 82.74%，两种新方法均 90.48%，但平均宽度从 63.72 bps 增至 117.03/109.81 bps；三组 MAE 均为 27.3754 bps。属于新增历史回放，没有修改本页原测试或生产默认区间，也不是点预测精度提升。

更新：2026-11-25（北京时间）。本页记录使用 **2026-09-01 至 11-20 的 81 天 raw** 完成的模型训练、验证选择、校准、11 月测试及 Agent 接入。结果属于**历史回放**。随后已增加 [RPC 与有界前瞻监测原型](../online_forecasting/README.md)，该原型的真实发布/评分与本页历史成绩分开保存和验证。

主要结果：下一小时波动率模型的测试 MAE 为 **21.4655 bps**，低于持续性基线的 **24.6030 bps**；组合特征的额外差异很小，尚无稳定改进的证据。目标为 90% 的波动率区间实际覆盖 **83.54%**，存在覆盖不足。收益预测没有体现出可用的方向优势，固定成本和区间规则下 **480 次全部观望、零交易**。这些负面结果保留在报告和图中。

## 1. 怎样运行

在项目根目录执行。前三项及绘图不调用 LLM 或 RPC：

```bash
# 新环境安装训练和绘图依赖
.venv/bin/python -m pip install -r requirements-forecast.txt

# 先训练、验证选择、校准并冻结；此步不读取 11 月测试数据
.venv/bin/python -m onchain_agent train-forecast

# 显式打开保留测试；只评分，不重训、不更换模型
.venv/bin/python -m onchain_agent evaluate-forecast

# 回放指定历史时点；只使用截止前的输入，不读取未来标签或测试成绩
.venv/bin/python -m onchain_agent forecast --as-of 2026-11-12T12:00:00Z

# 重建四张英文图及 PDF
.venv/bin/python -m onchain_agent.forecast_plot

# 让 Agent 调用工具、解释结果、检查缺口并生成可核验报告
.venv/bin/python -m onchain_agent run --no-memory --reasoning low '只使用冻结模型和本地数据：回放2026-11-12 12:00 UTC，说明下一小时波动率、收益预测区间与ETH研究信号。再报告11月保留测试的基线比较和实际覆盖率，明确这是事后评估，不参与该时点信号计算。不要调用RPC。'
```

`--no-memory` 仅隔离旧笔记，保留工具和自检；默认启用记忆也可以运行。示例使用低 reasoning 设置，不改变数值模型。

模型和结果保存在 `reports/forecasting/eth-hourly-v1/`。同一版本再次训练会核验并复用冻结产物；已有测试再次评估会读取经过哈希检查的结果。程序拒绝静默覆盖不同方案或核心代码变更。**11 月测试成绩现已查看，不能在其上改模型、调阈值后继续称其为未接触测试集。** 后续改进需要新版本和另留评估时段，不要删除冻结目录来掩盖实验历史。

`reports/` 不随 Git 自动上传。另一台机器需要相同 raw/status、代码与依赖，再执行上述命令；分享 PPT 时应另外提供图片/PDF，分享完整研究证据时提供整个模型目录及所需输入。

## 2. 实验时间与防泄漏规则

配置见 [forecast_plan.json](../../research/forecast_plan.json)，模型版本 `eth-hourly-v1`。全部时间为 UTC，结束边界不包含在内。

| 分区 | 日期区间 | 实际有效小时数 | 用途 |
| --- | --- | ---: | --- |
| 训练 | `[09-01, 10-16)` | 1,055 | 拟合标准化和模型参数 |
| 验证 | `[10-16, 10-24)` | 192 | 按 MAE 选择模型和特征方案 |
| 校准 | `[10-24, 11-01)` | 192 | 模型固定后计算残差区间 |
| 测试 | `[11-01, 11-21)` | 480 | 一次评分，保留全部 480 小时和失败结果 |

训练前冻结候选、时间切分、成本与信号规则。代码在加载测试数据前保存 `holdout_opened.json`，记录已冻结模型的哈希。测试期不重训、不重新校准、不根据测试成绩选择模型。

每小时预测一次，使用过去 24 小时特征，目标是下一小时。五分钟边界价格只使用**严格早于边界**的 Swap；未来目标与特征分别生成。跨越分区结束边界的标签会被排除，标准化只拟合训练段。初始小时缺少历史报价/回看窗口，不倒填未来价格。

10 月此前已用于探索，不能包装成全新独立研究样本。本次代码训练和选模未使用 11 月评分；本地标记与哈希记录可追溯运行顺序，但不是外部时间戳存证，也不能证明团队此前从未接触过这些文件。

## 3. 预测什么、使用哪些特征

**波动率目标**：下一小时 12 个五分钟对数收益的平方和开根号，再乘 10,000，单位 bps，非年化。它表示变化幅度，不表示价格会上涨。

**收益目标**：下一小时末与当前小时末的池内 WETH/USDC 价格之比取对数，再乘 10,000。1 bps = 0.01%；它是本池报价的收益，并非全市场 ETH 最优可执行价格。

常见特征共 14 项：最近一小时 RV、过去六小时 RV 均值、过去 24 小时 RV、最近一小时/24 小时收益、成交额对数、成交额相对 24 小时均值的比例、Swap 数量对数、大额金额占比、有符号/绝对买卖不平衡、小时内活跃流动性对数变化、小时的正弦/余弦编码。大额阈值固定为 **≥100,000 USDC/Swap**。

额外检验三种交互项：

| 交互项 | 研究假设 |
| --- | --- |
| 有符号流量不平衡 × 大额成交金额占比 | 方向性交易与大额集中同时出现时，可能带来额外信息 |
| 最近小时成交额 / 24 小时均值 × 最近小时 RV | 活跃度相对提升可能改变当前波动的延续性 |
| 大额金额占比 × 小时内活跃流动性对数变化 | 同等大额交易占比在不同活跃流动性状态下可能有不同表现 |

这里的活跃流动性来自 Swap 字段，比较本小时首尾 Swap；跨 tick 本身也会改变该值。**不能将它称为全池 TVL 或 LP 净撤资。** 这些是待检验的预测特征，不是已经证实的经济因果。

每个目标比较训练均值、沿用上一小时目标的持续性基线，以及正则化线性模型 Ridge（alpha 10/100）和浅层梯度提升树；收益额外比较零收益基线。Ridge 的标准化使用训练均值与标准差；树模型固定 80 棵、深度 2、最小叶节点 32、学习率 0.05、Huber 损失及随机种子。方法实现参见 [Ridge 官方文档](https://scikit-learn.org/stable/modules/generated/sklearn.linear_model.Ridge.html) 和 [GradientBoostingRegressor 官方文档](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.GradientBoostingRegressor.html)。

先按验证 MAE 选出常见特征、全部交互项各自的配置，再与基线比较选择主模型。三种消融各移除一个交互项，保持全部交互项方案的模型配置。校准后不重拟合。模型保存为可读 JSON，不加载 pickle；导出预测与 scikit-learn 预测经过一致性检查。

本次训练的是数值预测模型，**没有微调 GPT，也没有训练 Transformer**。LLM 负责调用、解释和自检，预测数字由已冻结的模型产生。

## 4. 预测区间及实际表现

用 192 个校准小时的绝对预测残差排序，取 `ceil((n+1)×0.9)` 位置的残差作为半径，构成点预测上下界；波动率下界截断为零。其形式参考 [conformal prediction 入门论文](https://arxiv.org/abs/2107.07511)。时间序列相关和分布变化会影响覆盖，90% 是校准目标，**不是单次预测正确概率、交易胜率或部署保证**。

预先选中的主模型为波动率 `common/boosting`、收益 `baseline/training_mean`。测试均使用相同 480 小时，下表为舍入后的结果：

| 波动率方案 | MAE（bps，越低越好） | 实际覆盖率 | 平均区间宽度（bps） |
| --- | ---: | ---: | ---: |
| 训练均值 | 27.9926 | 80.21% | 78.35 |
| 上一小时持续性 | 24.6030 | 83.54% | 76.56 |
| **常见特征 + 提升树（预选主模型）** | **21.4655** | **83.54%** | **62.64** |
| 全部交互项 + 提升树 | 21.4264 | 83.54% | 62.08 |
| 移除流量 × 大额占比 | 21.4515 | 83.33% | 61.63 |
| 移除活跃度 × RV | 21.4722 | 83.96% | 63.37 |
| 移除流动性变化 × 大额占比 | 21.4845 | 83.13% | 62.37 |

组合版本比常见特征版本只少约 **0.0391 bps MAE**，没有进行差异显著性证明，也没有据此更换预选模型。能报告的是“已完成组合特征及消融比较”；不能报告“组合特征已稳定提升预测”。

| 收益方案 | MAE（bps） | 实际覆盖率 | 平均区间宽度（bps） |
| --- | ---: | ---: | ---: |
| **训练均值（预选主模型）** | **43.7470** | **83.96%** | **144.76** |
| 上一小时持续性 | 65.2202 | 81.46% | 190.58 |
| 零收益 | 43.7343 | 83.96% | 144.51 |
| 常见特征 + Ridge 100 | 43.8812 | 84.38% | 144.22 |
| 全部交互项 + Ridge 100 | 44.1175 | 83.54% | 139.94 |

收益模型在验证阶段选择了简单基线；测试中该模型甚至没有优于零收益 MAE。因此没有依据宣称掌握了可靠涨跌预测。完整候选验证成绩在 `validation_scores.csv`，完整测试模型/消融结果在 `evaluation/summary.json`。

两个主模型的区间都覆盖不足，测试段不能用于重新调宽区间然后宣称独立验证通过。后续可将滚动校准、分市场状态校准作为新版本研究，并在另外保留的日期检验覆盖和宽度。

## 5. ETH 买入、卖出、观望与不可用

冻结假设：每边手续费 5 bps、滑点 5 bps、gas 2 bps，额外信号缓冲 5 bps；这些是**假设成本**，不是逐笔实测费用。将双边成本换为对数收益门槛，再加缓冲，约 **29.0144 bps**。

- 收益区间下界高于正门槛：`buy`，表示研究上的增持信号。
- 收益区间上界低于负门槛：`sell`，表示减少已有 ETH，**不表示开空**。
- 输入有效但未越过门槛：`observe`。
- 输入缺失、过期或模型不可用：`unavailable`，不返回虚构预测，不与观望混淆。

简化策略从现金开始，仅模拟 buy 信号：决策后五分钟价格网格入场，下一小时末离场，每次完整使用模拟资金，双边扣费；同一小时不能用已知收盘价假装立即成交。网格入场必须引用决策后的交易；它仍是现货报价代理，不是订单成交仿真。收益目标为整小时，而执行收益另用延迟后窗口计算，二者不混用。

测试结果：buy 0、sell 0、observe 480；模拟成交 0，换手腿数 0，净收益 0%，成交结束时最大回撤 0%，胜率无定义。相同成本假设下买入持有为 **−28.2966%**，但现金避开这段下跌不证明模型能盈利或能预测熊市。这个测试不能展示虚构的成功买卖案例。

实际历史回放：`2026-11-12 12:00 UTC`，目标 `[12:00, 13:00)`，输入窗口 `[11-11 12:00, 11-12 12:00)`：

| 输出 | 结果（bps） |
| --- | ---: |
| 下一小时 RV 点预测 | 59.1797 |
| RV 区间 | [26.9308, 91.4285] |
| 下一小时收益点预测 | 0.1220 |
| 收益区间 | [−72.2573, 72.5013] |
| 研究信号 | **observe** |

当前库只到 11 月 20 日，所以查询 `2026-11-25T12:00:00Z` 会报告缺输入、不可用，不会以旧日预测替代“现在”。当前 CLI 是历史回放入口，不自动调用 RPC 补齐。

## 6. 数据失败如何处理

模型要求过去 24 个连续小时有有效 RV/价格，五分钟网格价格最多沿用 900 秒，最新小时至少 20 条 Swap，最新小时活跃流动性变化可计算，特征有限值。不能用未来报价倒填，也没有已验证的插补/降级模型；不满足条件就拒绝预测。

基础 `data_quality.forecast_use=not_assessed` 表示本地采集检查不负责批准模型。预测工具另给 `input_quality.status=passed_for_historical_replay` 表示通过这一模型的输入条件，两者不等同于预测准确或可盈利。

回放会读取、校验所需 UTC 日的完整 raw/status 文件，再将模型输入严格裁剪到 `as_of` 之前。因此数值预测不使用截止后的交易或未来标签，但文件级完整性检查使用的是事后完整文件。这是历史回放，不是“当时已在线采集并发布预测”的证明；独立链上来源和全量性仍未核验。

## 7. Agent 接入与验证记录

该阶段新增两个 MCP 工具，工具数当时为 **15**（随后在线原型扩展为 17）：

| 工具 | 作用 |
| --- | --- |
| `get_eth_forecast(as_of)` | 加载冻结模型，检查历史输入，返回预测、区间、信号、截止时间和证据；不训练、不读取未来评分 |
| `get_forecast_study()` | 读取已保存且哈希通过的测试结果；不会隐式打开新测试或重新训练 |

真实 GPT‑6.1 Sol 运行已完成，耗时 **176.361 秒**：调用两个预测工具，识别缺少输入日期的专门质量检查，宿主自检补查一次 `get_data_quality`，修订后 **17 条结构化数值核验通过**。全程没有 RPC。模型回答明确区分了历史回放、事后测试、名义覆盖目标与当前建议。

本机证据：[完整回答](../../reports/20261124T175652Z-1b584996/report.md)、[运行元数据](../../reports/20261124T175652Z-1b584996/run.json)、[工具证据](../../reports/20261124T175652Z-1b584996/tool_results.jsonl)。目录名按 UTC，日期与北京时间差一天正常。

工程验证包括未来标签变动不改变特征、切分边界、陈旧价格/缺小时拒绝、校准不改选模、模型 JSON 预测一致性、冻结产物篡改拒绝、延迟成交及费用、sell 不当作开空、校准晚于预测时点拒绝和缺输入不返回数字。另核对回放与批量测试同一时点预测一致，并验证缺当前日期/空目录返回不可用。全部 **104 项测试、11 道离线工具题通过**，合并回放/评估的 **108 条工具数值事实**通过核验；这些不是 LLM 正确率或预测准确率。[验证清单与日志](../../reports/forecasting/eth-hourly-v1/validation/checks.json) 随产物保存。

## 8. PPT 可以直接使用的图

四张均为英文，3200×1800 PNG、矢量 SVG，另有[四页 PDF](../../reports/forecasting/eth-hourly-v1/presentation/forecast_results.pdf)。没有挑选最佳时段，保留整个 480 小时测试和区间失效部分。

| 图 | 下载 | 可讲的结论 |
| --- | --- | --- |
| 01 波动率预测与区间 | [PNG](../../reports/forecasting/eth-hourly-v1/presentation/01_volatility_forecast.png) · [SVG](../../reports/forecasting/eth-hourly-v1/presentation/01_volatility_forecast.svg) | 已实现历史预测，但极端波动仍会超出区间 |
| 02 特征与消融比较 | [PNG](../../reports/forecasting/eth-hourly-v1/presentation/02_features_and_ablations.png) · [SVG](../../reports/forecasting/eth-hourly-v1/presentation/02_features_and_ablations.svg) | 主模型优于持续性基线，组合项额外差异很小 |
| 03 区间覆盖与宽度 | [PNG](../../reports/forecasting/eth-hourly-v1/presentation/03_interval_reliability.png) · [SVG](../../reports/forecasting/eth-hourly-v1/presentation/03_interval_reliability.svg) | 能量化不确定性，也能识别覆盖不足 |
| 04 ETH 研究信号 | [PNG](../../reports/forecasting/eth-hourly-v1/presentation/04_research_signals.png) · [SVG](../../reports/forecasting/eth-hourly-v1/presentation/04_research_signals.svg) | 证据不足时观望，不制造买卖建议或收益 |

可用英文说明：

> We implemented an evidence-driven historical forecasting workflow with frozen temporal splits, feature ablations, calibrated prediction intervals, and cost-aware ETH research signals. The selected volatility model reduced test MAE relative to persistence, while interval coverage fell below its nominal target and the return model produced no trades under the frozen rule. Live forecasting and prospective evaluation remain future work.

对应老师的建议，现在已经落地：有界的证据缺口自检与补查、组合特征/消融实验、数据驱动的区间估计及实际覆盖评估、缺数据拒绝预测。创新表述应聚焦这套可核验研究流程及其测量结果；Ridge、提升树、残差区间和 LLM 工具调用本身都是已有方法，正式自检对照实验尚待完成。

## 9. 关键文件与后续工作

| 文件 | 作用 |
| --- | --- |
| [forecast_features.py](../../onchain_agent/forecast_features.py) | 过去窗口、组合特征、未来标签及延迟执行代理 |
| [forecast_models.py](../../onchain_agent/forecast_models.py) | 基线/Ridge/树模型、JSON 推理、残差区间与成本规则 |
| [forecasting.py](../../onchain_agent/forecasting.py) | 冻结、校准、测试、版本核验、回放和工具结果 |
| [forecast_plot.py](../../onchain_agent/forecast_plot.py) | 从冻结测试结果导出英文图表与 PDF |
| [forecast_plan.json](../../research/forecast_plan.json) | 冻结参数、切分、特征组和成本假设 |

模型目录保留 `bundle.json`、`plan.json`、`manifest.json`、`validation_scores.csv`、`holdout_opened.json`；`evaluation/` 包含完整预测 CSV、策略 CSV、评分、排除清单与哈希。`source_snapshot/` 保存本版数值核心源码、方案和依赖文件，便于以后在隔离副本中复现；`validation/` 保存测试与检查记录。`presentation/manifest.json` 记录图表与脚本来源。哈希帮助核对文件，不等于链上存证。

接下来优先完成：独立来源抽查；在新保留时段评估区间改进与稳定性；正式自检开/关的多题对照；接入按需新数据、保存先于目标结果的预测并到期评分。实际交易执行研究还需历史 gas、价格/流动性状态与订单规模；当前不应把本轮原型包装成可盈利交易系统。
