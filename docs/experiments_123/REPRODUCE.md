# Reproduce and inspect

在项目根目录执行。依赖沿用 `.venv`、已有 requirements 与 `requirements-forecast.txt`、`requirements-live.txt`。不需要微调 LLM；agent 实验会实际调用 `.env` 中配置的模型接口，采集会实际访问已配置的 RPC。不要把密钥写入报告或提交 Git。

## 直接查看本轮交付

- [总结](README.md)、[方法](METHODS.md)、`results/` 中的 JSON/CSV。
- `figures/` 中七组英文 PNG/PDF，适合放入 PPT。
- `results/agent_trials.csv`：全部预定问答尝试，含初答/最终评分、失败、耗时和用量。
- `results/blinded_review_cards.json`：带实际工具证据的初末稿；人工评分栏为空。审阅者完成前不应看 `review_unblinding_key.json`。
- `results/corruption_records.csv`：2,304 条窗口/条件/政策记录，包含 clean 标签哈希和预测接受状态。
- `results/calibration_predictions.csv`：所有回放小时的三种区间、成熟标签截止时间和是否纳入评分。
- `protocol/`：方案登记、代码及输入哈希的封存副本。

完整原始运行证据另在被 Git 忽略的 `reports/experiments-123-v1/`：agent 的各次 prompt、初答/最终答、工具返回、接口用量审计、故障；新 RPC 日窗口清单；原始逐预测结果。真实 RPC 日窗口与批次缓存位于 `data/live_stream/`，保留 manifest 和哈希。共享目录的结果不包含密钥，也不包含私有推理。

## 本机重算与验证

```bash
.venv/bin/python -m unittest tests.test_experiments -v
.venv/bin/python -m onchain_agent.experiments.agent_run freeze
.venv/bin/python -m onchain_agent.experiments.calibration freeze
```

当封存已存在时，这两个 freeze 命令只验证，不会重新写入封存记录。旧模型的 `load_bundle()` 和原评测 `verify_seal()` 也应通过。本轮既不改旧模型核心代码，也不覆盖 v1 受控评测。

重新生成评分导出和图片，不重新调用 API：

```bash
.venv/bin/python -m onchain_agent.experiments.summarize
.venv/bin/python -m onchain_agent.experiments.plots
.venv/bin/python -m onchain_agent.experiments.query_audit
.venv/bin/python -m onchain_agent.experiments.integrity
.venv/bin/python -m onchain_agent.experiments.report
```

完成本轮运行用到的各条命令：

```bash
# 登记方案：已存在时核对计划哈希
.venv/bin/python -m onchain_agent.experiments.common

# 新日期采集：复用成功日与批次；失败保留记录
.venv/bin/python -m onchain_agent.experiments.collect

# 已封存的问答实验：已结束项不重复调用；中断项保留为失败
.venv/bin/python -m onchain_agent.experiments.agent_run run

# 旧数据上的缺失诊断：不需要 API，不修改原始输入
.venv/bin/python -m onchain_agent.experiments.corruption

# 必须先完成采集；只运行已经封存的校准规则
.venv/bin/python -m onchain_agent.experiments.calibration

# 导出报告/作图
.venv/bin/python -m onchain_agent.experiments.summarize
.venv/bin/python -m onchain_agent.experiments.plots
```

问答输入副本由 `agent_cases` 在首次封存前构建。由于题目包含故障副本，不能直接把原始文件当成所有题的输入。其工具 `data_root` 是本机绝对路径；克隆后应在**新的研究版本/目录**重新构建、记录新路径与封存，不能修改旧封存后冒充同一批实验。不要删除已完成 trial 的 `spec/result` 来只重跑失败项并替换分母。若开展完整复跑，另开版本目录保留两批。

初次连接预检使用非评分日期 10 月 1 日；发现 SDK 会拼接公开进度文字和末尾 JSON 后，解析器在评分封存前完成兼容。预检不计入 162 次正式试验，预检记录原样保留。

## 代码分工

| 文件 | 工作 |
| --- | --- |
| `common.py` | 计划登记、哈希、原子 JSON 保存 |
| `collect.py` | 新日期完整日窗口采集，限速、续传和证据清单 |
| `agent_cases.py` | 完整日题目副本、故障注入、独立 SQLite 参考 |
| `agent_tools.py` | 限定到个案目录的生产统计工具；共享工具预算与重复查询记录 |
| `agent_run.py` | 封存、三组两阶段真实调用、隔离、外部截止和保留失败 |
| `agent_score.py` | 结构化报告解析、数值/状态/引用检查 |
| `corruption.py` | 48 个窗口的输入故障、检查/模拟恢复和固定模型预测 |
| `calibration.py` | 到期后才更新的滚动/自适应区间、历史回放和评分 |
| `summarize.py` | 逐次评分、CSV、盲化人工审阅材料 |
| `plots.py` | 从保存结果制作英文 PNG/PDF |
| `query_audit.py` | 描述性核对第二阶段查询及来源哈希重叠，不取代主评分 |
| `integrity.py` | 最终核查封存、预算、干净标签、新日窗口和时间顺序 |
| `report.py` | 只从完成且通过审计的结果生成最终总结 |

所有文件位于 `onchain_agent/experiments/`。这轮是新增实验模块，没有把自适应区间替换成默认生产模型，也没有启用自动交易。新增实验接口不是额外的生产 MCP 工具。
