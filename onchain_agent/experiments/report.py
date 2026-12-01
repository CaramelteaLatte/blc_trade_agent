"""Build the final narrative from completed, audited outputs."""
import json
from .common import ROOT,OUTPUT,save,now
from .summarize import DOCS


def build():
    read=lambda path:json.loads(path.read_text())
    a=read(DOCS/'results/agent_summary.json');c=read(DOCS/'results/corruption_summary.json');f=read(DOCS/'results/calibration_summary.json');audit=read(DOCS/'results/integrity.json')
    tests=read(DOCS/'results/verification.json')
    if a['missing'] or not audit['passed'] or not tests['passed']:raise ValueError('Do not publish an incomplete or invalid result as final')
    labels={'continue':'继续作答','generic_review':'通用自检','evidence_review':'链上证据自检'}
    agent_table='\n'.join(f"| {labels[k]} | {v['completed']}/{v['scheduled']} | {v['correct_fields']}/{v['required_fields']} | {v['task_pass']}/{v['recorded']} | {v['fields_fixed']} / {v['fields_regressed']} | {v['median_seconds']:.2f} | {v['trials_with_new_review_queries']} |" for k,v in a['arms'].items())
    methods={'frozen_original':'原固定区间','rolling_residual_168h':'168h 滚动区间','adaptive_residual_168h':'168h 自适应区间'}
    forecast_table='\n'.join(f"| {methods[k]} | {v['n']} | {v['coverage']:.2%} | {v['mean_width_bps']:.4f} | {v['interval_score']:.4f} | {v['mae_bps']:.4f} | {v['worst_daily_coverage']:.2%} |" for k,v in f['methods'].items())
    baseline=c['policies']['no_structural_gate'];current=c['policies']['current_gate'];repair=c['policies']['gate_and_repair'];independent=c['policies']['independent_check_and_repair_simulated']
    names={'clean':'完整输入','random_1pct':'随机漏 1%','random_5pct':'随机漏 5%','random_10pct':'随机漏 10%','known_gap_5m':'已知缺口 5min','known_gap_15m':'已知缺口 15min','known_gap_60m':'已知缺口 60min','duplicate':'重复日志','stale_20m':'最后 20min 缺失','rpc_timeout':'RPC 失败','repair_unavailable':'补采仍失败','verified_empty_batch':'核对为空的批次'}
    fault_table='\n'.join(f"| {names[s]} | {baseline[s]['accepted']}/48 | {current[s]['accepted']}/48 | {repair[s]['accepted']}/48 | {independent[s]['accepted']}/48 | {current[s]['undetected_corruption']}/48 |" for s in names)
    same=all(v['correct_fields']==v['required_fields'] for v in a['arms'].values())
    agent_conclusion=('三组全部指定字段均正确，自检没有带来额外字段准确率收益。' if same else '三组字段成绩存在差异；应结合失败类型和初末稿变化理解，不能只用最终百分比归因于自检。')
    fixed=f['methods']['frozen_original'];rolling=f['methods']['rolling_residual_168h'];adaptive=f['methods']['adaptive_residual_168h']
    inv=read(OUTPUT/'new_period/inventory.json');event_count=sum(d.get('logs',0) for d in inv['days']);requests=sum(sum(a.get('requests',0) for a in d.get('attempts',[])) for d in inv['days'])
    agent_records=read(DOCS/'results/agent_scores.json')
    model_requests=sum(r['llm_requests'] for r in agent_records)
    content=f'''# 三项实验：完整结果与结论

完成日期：2026-11-30。对应本轮约定的 **1）真实研究任务自检对照；2）缺失数据与预测可用性；3）新增日期的区间校准**。实验代码、实际调用、逐条结果、英文图表和复现材料均已生成；原有模型、旧评测和原始数据保持其封存哈希。

**[方法与边界](METHODS.md) · [复现命令](REPRODUCE.md) · [完整性审计](results/integrity.json)**

验证：[{tests['tests']} 项自动化测试通过](results/verification.json)，其中新增实验测试 {tests['new_experiment_tests']} 项。

## 交付了什么

| 项目 | 实际完成 |
| --- | --- |
| Agent 对照 | 18 题 × 3 条件 × 3 次重复 = 162 个真实问答试次，合计 {model_requests} 个 harness 模型请求；初答与修订、工具证据、耗时与用量逐条保留 |
| 故障研究 | 48 个历史窗口 × 12 种输入条件 × 4 种政策 = 2,304 条结果；标签保持干净；补采/独立来源为明确标注的模拟 |
| 新日期采集 | UTC 11 月 21–29 日，{inv['complete_days']}/9 个完整日，{event_count:,} 条事件；本轮成功/失败尝试记录合计 {requests:,} 次 RPC 调用，含缓存锚点核对；不是美元费用 |
| 区间研究 | 原模型不重训；216 个名义回放小时，排除曾联调的 24、25 日，计划评分 168 小时；实际样本见下表 |
| 展示材料 | 7 组英文 PNG/PDF、CSV/JSON、封存记录及盲化正文审阅卡 |

## 1. 更接近真实问题的自检，有没有帮助？

三组共享生产统计工具和相同总预算，并且都有第二阶段；区别仅在第二阶段是继续作答、普通检查还是链上证据检查。相比旧的几十条样本评测，这次查询的是完整日数据，并包含多步算术、跨日加权、时区缺日、不可信笔记和静默漏采。评分参考独立用 SQLite 解码聚合。

| 条件 | 试次完成 | 字段正确 | 完整任务通过 | 字段纠正 / 退化 | 完成项中位秒数 | 有新增成功补查的试次 |
| --- | --- | --- | --- | --- | --- | --- |
{agent_table}

**结论：{agent_conclusion}** 额外查询及更长解释不能自动算作改进。共同的初始提示已经提供质量与计算口径规则，工具也能直接返回多数指标，存在天花板效应；不能据此推断开放式、证据不充分问题的自检也没有价值。初答、最终稿及调用差异都在 [逐次评分](results/agent_trials.csv) 中，三个重复并不是三组独立研究题。

“完整任务”另外检查状态和引用 ID 是否存在，**不代表自然语言正文全部经过事实核验**。正文人工评分尚未完成；[盲化审阅卡](results/blinded_review_cards.json) 的人工字段留空，揭盲键单独保存。当前结果不能证明完整生产 agent 在开放式问题上普遍降低幻觉。

![Agent accuracy](figures/01_agent_accuracy.png)

![Agent cost and follow-up](figures/02_agent_cost_and_followup.png)

## 2. 缺数据时，什么时候应当拒绝预测？

以下均为每种情况 48 个固定窗口，表内是**允许输出预测的次数**，越多不一定越好；最后一列才显示当前检查未发现损坏却接受的次数。

| 输入条件 | 无结构检查 | 当前检查 | 检查＋模拟补采 | 模拟独立核验＋补采 | 当前检查漏过损坏 |
| --- | --- | --- | --- | --- | --- |
{fault_table}

**结论：本地质量检查能识别显式缺口、重复和过旧价格，但不能证明接口没有静默漏采。** 三档随机删除共 {sum(current[s]['undetected_corruption'] for s in ['random_1pct','random_5pct','random_10pct'])}/144 个损坏窗口通过当前检查；clean 与空批次控制没有误拒。独立来源比较在这个理想模拟中能够发现漏采，真实系统仍需要独立数据源或更强的链上完整性证据。

完整输入在这 48 小时子样本的 MAE 为 **{current['clean']['mae_bps']:.4f} bps**，区间覆盖 **{current['clean']['coverage']:.2%}**。随机漏 10% 后，仍接受 48/48 次，MAE 为 **{current['random_10pct']['mae_bps']:.4f} bps**，与 clean 点预测平均相差 **{current['random_10pct']['mean_point_deviation_bps']:.4f} bps**。这说明本批样本对随机删点的点预测变化较小，不能推出漏采是安全的；对描述性成交额、极端交易或不同缺口分布也不能作相同保证。

模拟补采成功后恢复 clean 预测，是因为模拟源返回了完整参考；不是“真实补采成功率 100%”。已知补采失败时保持不可用。缺失后的 MAE 只对被接受预测计算，拒绝数同时保留。旧数据已看过结果，这一实验只用于诊断。

![Data quality gates](figures/03_data_quality_gates.png)

![Forecast effect](figures/04_data_quality_forecast_effect.png)

## 3. 滚动区间是否改善了不确定性表达？

新增日期按时间回放，未来一小时标签要在结束后 15 分钟才可更新后续区间。三种方法共享完全相同的点预测；固定窗口和自适应步长先封存，没有根据新增成绩调参。评分为 UTC 11 月 21–23 日与 26–29 日，共 7 天。90% 是名义目标。

| 方法 | 评分小时 | 实际覆盖 | 平均宽度 bps | Interval score ↓ | 点预测 MAE bps | 最差日覆盖 |
| --- | --- | --- | --- | --- | --- | --- |
{forecast_table}

相对原区间，滚动方法覆盖变化 **{(rolling['coverage']-fixed['coverage'])*100:+.2f} 个百分点**、宽度变化 **{rolling['mean_width_bps']-fixed['mean_width_bps']:+.4f} bps**；自适应方法覆盖变化 **{(adaptive['coverage']-fixed['coverage'])*100:+.2f} 个百分点**、宽度变化 **{adaptive['mean_width_bps']-fixed['mean_width_bps']:+.4f} bps**。应同时看宽度、漏覆盖惩罚和逐日表现，不能只挑覆盖率更高的一组。

两种新方法在本段的覆盖次数相同；自适应区间平均比滚动区间窄 **{(1-adaptive['mean_width_bps']/rolling['mean_width_bps'])*100:.2f}%**，但 interval score 更高，因此不能说自适应全面占优。新方法最差日覆盖仍为 **{adaptive['worst_daily_coverage']:.2%}**，整体接近 90% 并不代表每一天都达到 90%。本轮支持“滚动校准改善这段样本的区间覆盖”，还不支持“预测更准”或“已保证长期可靠”。

**这是历史回放，不是当时已发布的实时预测。** 新数据实际在本轮采集；24、25 日此前用于工程联调，所以不评分，但其到期标签可以进入以后区间。区间改进没有训练新点模型，不代表方向预测或收益提高。只有 7 个日块，bootstrap 区间很有限，不能声称长期达到 90% 覆盖或统计显著优于基线。

![Interval comparison](figures/05_interval_calibration.png)

![Time-series intervals](figures/06_forecast_intervals.png)

![Daily coverage](figures/07_daily_interval_coverage.png)

完整逐小时数据、置信区间、数据来源和不可用小时见 [校准结果](results/calibration_summary.json) 与 [CSV](results/calibration_predictions.csv)。

## PPT 可以怎样表述

> We evaluated domain-specific evidence review on full-day on-chain research tasks, stress-tested forecast validity under data corruption, and compared fixed, rolling and adaptive prediction intervals using delayed-label chronological replay. The results distinguish answer correctness, data completeness and uncertainty calibration, without claiming trading profitability.

可以展示真实负面结果：**更多自检不一定提高已正确的回答；本地一致不等于完整；更高覆盖也要结合区间宽度判断。** 项目增量是可复现的领域评测、质量约束和证据链，而不是把已有 self-refinement 或 conformal 方法说成全新算法。

这轮没有替换默认生产区间、微调 LLM 或新增自动交易。独立人工正文评分、真实独立来源核验、更多未使用日期/市场状态以及持续在线前瞻验证仍是后续工作，不能算成本轮已经验证的能力。
'''
    (DOCS/'README.md').write_text(content)
    save(DOCS/'results/publication.json',dict(created_at_utc=now(),agent_trials=162,corruption_records=2304,planned_scored_hours=168,figures=7,integrity_passed=audit['passed']))

if __name__=='__main__':build()
