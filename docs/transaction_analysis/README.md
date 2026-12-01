# 交易数据分析与图表说明

这份文档用于中期报告准备，说明项目已经实现的历史交易数据分析能力、图表中的主要发现，以及如何复算和使用图表。图表使用英文，说明使用中文。

**主展示样本为 2026 年 10 月 1—10 日（UTC），总成交额为 351,646,031.648513 USDC，约 3.5165 亿 USDC。** 另提供 10 月 1—31 日的补充版本。所有统计均来自本地 raw 日志，不依赖队友提供的 processed 结果。

更新日期：2026-11-18。返回 [项目主 README](../../README.md)。

## 1. 数据范围与金额口径

研究对象为 Ethereum 上配置的一个 Uniswap v3 USDC/WETH 池：

```text
0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640
```

| 指标 | 十天主展示版 | 31 天补充版 |
| --- | ---: | ---: |
| UTC 日期（包含首尾日） | 2026-10-01 至 2026-10-10 | 2026-10-01 至 2026-10-31 |
| 原始事件数 | 75,009 | 198,390 |
| Swap 事件数 | 73,017 | 192,490 |
| 包含该池 Swap 的不同交易哈希数 | 71,969 | 187,983 |
| USDC 侧总成交额 | 351,646,031.648513 USDC | 1,538,023,251.453624 USDC |
| ≥100,000 USDC 的 Swap 数 | 375 | 1,799 |
| 大额 Swap 次数占比 | 0.514% | 0.935% |
| 大额 Swap 金额占比 | 18.506% | 27.538% |

百分比保留三位小数，精确值在各版本的 `analysis.json` 中。两套数据的日期、总额和占比应分别使用；31 天补充图不改变原预测研究固定使用十天数据的训练/测试范围。

总成交额计算方法：

```text
USDC volume = sum(abs(Swap.amount0_raw)) / 1,000,000
```

本池 token0 按 USDC、6 位精度解释。每条 Swap 的 USDC 侧金额只计算一次，买入和卖出均计入；不把 WETH 侧折算后再次相加。这个量表示本池的成交规模，不表示总资产、净资金流入或投资收益。Swap 事件数也不等于独立交易数或用户数。

日期统一按 UTC 切分。例如十天版本的精确范围为 `[2026-10-01 00:00:00 UTC, 2026-10-11 00:00:00 UTC)`，不包含右端时刻。

## 2. 图表下载与使用

| 版本 | PDF | 完整文件包 | 计算结果 |
| --- | --- | --- | --- |
| 十天主展示版 | [七页 PDF](../../reports/transaction_analysis/2026-10-01_to_2026-10-10/transaction_analysis.pdf) | [完整 ZIP](../../reports/transaction_analysis/2026-10-01_to_2026-10-10/presentation_figures.zip) | [analysis.json](../../reports/transaction_analysis/2026-10-01_to_2026-10-10/analysis.json) |
| 31 天补充版 | [七页 PDF](../../reports/transaction_analysis/2026-10-01_to_2026-10-31/transaction_analysis.pdf) | [完整 ZIP](../../reports/transaction_analysis/2026-10-01_to_2026-10-31/presentation_figures.zip) | [analysis.json](../../reports/transaction_analysis/2026-10-01_to_2026-10-31/analysis.json) |

每套包含 **6 张分析图和 1 张总览图**：PNG 为 3200×1800，可直接放入 PPT；SVG 为矢量图，可放大或编辑；PDF 可直接翻阅。ZIP 同时包含图表、精确数据、中文简要说明和哈希清单。

这些链接指向本地生成产物。`reports/` 已被 Git 忽略，因此单独上传代码和本文档不会同时上传图片；队友需要取得 ZIP，或按第 5 节命令在具有相应 raw 数据的环境中重新生成。

## 3. 每张图表达什么

以下图表与结论均使用十天主展示样本。

### 01 — Daily USDC Trading Volume：每日成交额

![每日成交额](../../reports/transaction_analysis/2026-10-01_to_2026-10-10/01_daily_usdc_volume.png)

横轴是 UTC 日期，纵轴是百万 USDC；柱顶数字保留两位小数，深色柱标记最高成交额日。

- 十天总成交额为 **351,646,031.648513 USDC**。
- 10 月 8 日成交额最高，为 **77,325,273.742395 USDC**，约 7,732.53 万。
- 10 月 10 日成交额最低，为 **10,988,262.662482 USDC**，约 1,098.83 万。

这张图展示了从原始交易日志计算日指标、汇总总金额和识别样本内高低峰的能力。日成交额变化本身不能解释外部原因，也不等于价格上涨或下跌。

### 02 — Trading Activity and Average Swap Size：交易次数与单笔规模

[查看图片](../../reports/transaction_analysis/2026-10-01_to_2026-10-10/02_activity_and_trade_size.png)

上图展示每天的 Swap 事件数，下图展示每日平均单笔 USDC 金额，计算为 `当日成交额 / 当日 Swap 数`。

**10 月 4 日交易次数最多，为 13,946 条；10 月 8 日成交额最高，当天有 8,938 条 Swap。** 两个高峰并非同一天。10 月 4 日平均每条 Swap 约 1,309.68 USDC，10 月 8 日约 8,651.29 USDC。

可以据此说明：衡量交易活跃程度时，需要同时看次数和单笔规模。更多交易事件不必然对应更多成交额，金额构成能帮助解释二者的差异；不能进一步推断哪一天由散户、机构或机器人主导。

### 03 — Large Swaps: Frequency vs. Volume Contribution：大额交易贡献

[查看图片](../../reports/transaction_analysis/2026-10-01_to_2026-10-10/03_large_swap_concentration.png)

大额交易定义为 **单条 Swap 的 USDC 侧金额至少 100,000 USDC**，包含恰好等于阈值的交易。图中橙色表示大额 Swap，浅蓝色表示其余 Swap，两条横柱均以 100% 为总量。

- 大额 Swap：**375 条**，占全部 Swap 次数的 **0.514%**。
- 大额 Swap 成交额：**65,075,054.509468 USDC**，占总成交额的 **18.506%**。

这张图表明：少量大额交易事件对成交额有明显贡献，次数占比与金额占比需要分别衡量。但大额交易并未贡献本样本的大多数成交额，交易规模也不能证明参与者身份。

### 04 — How Trade Size Changes the Picture：交易金额分布

[查看图片](../../reports/transaction_analysis/2026-10-01_to_2026-10-10/04_trade_size_distribution.png)

将每条 Swap 按 USDC 金额分入固定区间，同时比较次数占比与金额占比：

| 单条 Swap 金额（USDC） | 次数占比 | 金额占比 |
| --- | ---: | ---: |
| `[0, 100)` | 29.81% | 0.24% |
| `[100, 1,000)` | 41.55% | 2.70% |
| `[1,000, 10,000)` | 16.49% | 14.56% |
| `[10,000, 100,000)` | 11.65% | 63.99% |
| `≥100,000` | 0.51% | 18.51% |

区间左端包含、右端不包含；零金额事件保留在第一组。表中百分比经舍入，相加可能不恰好等于 100%。

主要发现是：**1 万至 10 万 USDC 的交易只占次数约 11.65%，却贡献约 63.99% 的成交额**。这比单独报告“大额交易多或少”更完整，能够展示交易规模分布与成交额构成。

### 05 — When Trading Activity Occurred：逐小时活跃度热图

[查看图片](../../reports/transaction_analysis/2026-10-01_to_2026-10-10/05_hourly_activity_heatmap.png)

每个格子代表某个 UTC 日期的一个小时。左图展示 Swap 次数，右图展示 USDC 成交额；两个面板分别使用自己的线性色标，不能直接比较左右两图同一颜色对应的数值。

- 次数高峰：**10 月 4 日 09:00—10:00 UTC，2,081 条 Swap**。
- 金额高峰：**10 月 8 日 15:00—16:00 UTC，10,508,102.790924 USDC**。

这些结果展示了事件时间解析、小时聚合和活跃时段定位的能力。它们是十天样本中的观测高峰，尚不足以证明每天某个时段存在稳定规律。

### 06 — Buy and Sell Activity in the Pool：池内买卖方向

[查看图片](../../reports/transaction_analysis/2026-10-01_to_2026-10-10/06_buy_sell_activity.png)

交易方向从交易者的 WETH 角度定义：

| 分类 | Swap 金额符号 | 十天 USDC 金额 |
| --- | --- | ---: |
| 买入 WETH | `amount0 > 0` 且 `amount1 < 0` | 173,324,171.267478 |
| 卖出 WETH | `amount0 < 0` 且 `amount1 > 0` | 178,321,860.381035 |

另有 5 条方向未分类的事件，其 USDC 侧金额合计为 0；它们仍保留在 Swap 总数中。上图比较逐日买卖金额，下图计算：

```text
方向不平衡 = (买入 WETH 的 USDC 金额 - 卖出 WETH 的 USDC 金额)
             / (买入 WETH 的 USDC 金额 + 卖出 WETH 的 USDC 金额)
```

正值表示买入侧金额较高，负值表示卖出侧较高。图中以百分比显示，十天版采用明确标注的 ±10% 对称坐标范围。

这张图展示了有符号金额解码与交易方向分析。它只覆盖本池的 Swap，不包含完整的流动性存取和跨市场交易，不能称为市场总体资金净流入。

### 00 — Historical On-Chain Transaction Analysis：分析总览

![历史交易分析总览](../../reports/transaction_analysis/2026-10-01_to_2026-10-10/00_analysis_overview.png)

把每日成交额、交易次数、大额贡献和小时热图放在同一页，适合作为结果总结。展示时强调：项目已能从 raw 日志解码、重算指标、比较交易结构，并给出可追溯的图表和数据。

## 4. 中期报告怎么讲

正文建议按 **01 → 02 → 03 → 05** 展示：先介绍样本规模，再说明次数与交易规模的差异，接着解释大额贡献，最后展示小时级分析。图 04 和 06 可放附录，图 00 可作总结页。

可直接使用的英文描述：

> We implemented a reproducible pipeline for analyzing historical on-chain transactions from raw event logs. For one Uniswap v3 pool over October 1–10, 2026 (UTC), the pipeline processed 73,017 swap events with a total USDC-side volume of 351.65 million USDC. It supports daily aggregation, trade-size analysis, large-swap concentration, hourly activity analysis, and buy/sell direction analysis. In this sample, swaps of at least 100,000 USDC represented approximately 0.514% of events but contributed 18.506% of volume.

这些图表对应“已经实现的历史分析能力”。原项目的历史预测实验应另外展示训练/测试切分、预测误差及基线比较；完整实时分析与预测仍按项目中期口径列为下一阶段工作。

## 5. 如何重新计算与生成

在项目根目录执行。输入需要包含同池的 `data/raw/events_YYYY-MM-DD.ndjson` 和对应 `fetch_status_YYYY-MM-DD.json`。绘图命令会校验所需日期，缺日或采集未完成时不会输出完整区间统计。

```bash
# 首次使用绘图功能时安装依赖
.venv/bin/python -m pip install -r requirements-research.txt

# 十天主展示版：end 为不包含的结束日期
.venv/bin/python -m onchain_agent.transaction_charts \
  --start 2026-10-01 --end 2026-10-11

# 31 天补充版
.venv/bin/python -m onchain_agent.transaction_charts \
  --start 2026-10-01 --end 2026-11-01
```

输出分别位于 `reports/transaction_analysis/2026-10-01_to_2026-10-10/` 和 `reports/transaction_analysis/2026-10-01_to_2026-10-31/`。命令只读取本地数据，不需要 LLM API、RPC 连接或模型训练。

实现代码：[transaction_charts.py](../../onchain_agent/transaction_charts.py)；金额、阈值、分箱、方向和时间边界测试：[test_transaction_charts.py](../../tests/test_transaction_charts.py)。

## 6. 文件与验证说明

| 文件 | 用途 |
| --- | --- |
| `00_*.png` 至 `06_*.png` | 直接插入 PPT 的高清图片 |
| `00_*.svg` 至 `06_*.svg` | 可缩放的矢量图 |
| `transaction_analysis.pdf` | 七页图表汇总 |
| `presentation_figures.zip` | 图表、数据和简要说明的分享包 |
| `daily_metrics.csv` | 精确日金额、次数、大额贡献和买卖方向 |
| `hourly_metrics.csv` | UTC 逐小时次数与成交额 |
| `trade_size_distribution.csv` | 金额分箱边界、次数、金额和占比 |
| `analysis.json` | 指标结果、定义、数据引用和局限 |
| `manifest.json` | 原始日志、采集状态、计算源码和输出文件哈希 |
| `guide.md` | 随图包生成的中文简要说明 |

导出时先用原始整数金额累计，再换算为 USDC；仅在绘图显示时使用舍入值。逐日结果与历史查询工具核对，逐小时及金额分组汇总也与总数核对。两个版本均已检查图片尺寸、PDF 页数、ZIP 完整性和清单哈希；项目完整测试共 70 项通过。

本地校验及文件哈希支持复现和修改检测，不等于独立验证了主网来源或全天日志完整性。当前统计范围是一个池，不能直接外推为整个 Ethereum 或加密市场；图表中的描述性关联也不能单独证明因果关系或可获利策略。
