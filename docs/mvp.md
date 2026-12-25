# IncFinder MVP 验收约定

包版本 `0.5.0rc2+rebuild.1` 面向 Linux / Python 3.12。`incfinder predict` 与 `python -m incfinder run` 共用 `pipeline.run`。两个入口的默认值、路径及退出码见[使用与迁移](usage.md)。

## 输入与计算

- 每次处理一份 FASTA、FASTQ 或其 gzip 文件。按零起点 `row_index` 区分同名记录，保留顺序、原标题及未计算原因。记录边界或质量长度损坏时终止。
- `direct` 仅对 200 至 10,000 bp 的整条记录评分。`weighted` 按原长计算权重，片段坐标从 1 开始且包含两端。10,199 bp 分成 5,000 和 5,199，10,200 bp 分成 10,000 和 200。全 N 不评分。
- 冻结 NTv3_650M_pre、两级各 500 树 RF、双向平均、原序列池化、右侧补齐、FP32 存储和 21 类标签顺序。[材料清单](../config/assets.json) SHA-256 为 `03a719bb355cb7a221d6ae60bb12dd7716eb9b28d8b68252eb2788dce19e66cc`，[阈值表](../config/thresholds.tsv)为 `29d6b71918a2a6eacb3d5ee6034b3d749617d0d4a98627c898953183cbd2260b`。

## 正式判定与候选

整条一级分数为各段一级概率乘片段长度之和除以原长。只有一级概率达到 0.5 的片段提供二级概率。各标签分数仍用原长作分母，缺失的片段概率保持缺失。整条一级达到 0.5 后，标签分数达到对应阈值才列入正式结果。没有正式命中时的 `Inc Unclassified` 不能解释为生物学阴性。

**七项修复**涉及 FASTQ 分隔、序列边缘空白、候选与正式命中共存、全部失败和部分有效的区分、流首 BOM、标题和 ID 保留、长度缺失语义。片段已有支持但整条未正式命中的其他标签列入 `candidate_labels`，不增加 `predicted_label_count`。不完整记录的片段证据另列。

**数值修复**只改变完整多段 `weighted` 的整条聚合精度。按已保存 FP32 所表示的精确值和整数长度计算，以阈值表的十进制值比较，含等号，写表时再转换显示分数。片段门控、阈值、分母、单段、`direct` 及不完整证据规则保持不变。显示值可能与阈值相同而精确值略低，复核时应使用原始概率和映射。

边界回归覆盖 33 个等长片段一级均为 0.5、7 个等长片段 IncC 均为 0.25、相邻值、两个问题同时发生、多标签及 21 类阈值两侧。验收要逐条比较门控、正式集合、标签数、候选、原因和缺失位置。

## 交付与验证

成功运行生成含 UTF-8 BOM 的 38 列 `sequence_results.csv`、状态为 `COMPLETE` 的 `run.json`、`details/records.jsonl` 和目录外的独立回执。`N > 0` 时还应有特征和概率数组。五种状态 `predicted`、`skipped`、`unscoreable`、`incomplete`、`failed` 的记录数之和等于 R。运行失败不发布，`verify` 使用原版本、原输入和可信回执只读核对。

[免模型示例](../README.md)的 `demo.fa` 应有 2 条记录、0 个计算单位。核心回归用 `python -m pytest -q tests_mvp`。维护时从 `incfinder/__main__.py` 进入 `pipeline.py`，输入和分段见 `reader.py`、`rules.py`，计算和写表见 `models.py`、`table.py`。旧版 `tests/` 的结果单列。

工程样例应包含能产生有效二级输出的记录。
T6 的 R/M/N 预期为 `direct` 6/6/3、
`weighted` 6/7/5。
复验时记录资源用量和重试成本。

## 本版验收记录

2026-12-25，[PR #1](https://github.com/chrisjack007/IncFinder_MVP_GitHub/pull/1)
合入 `main`，合并提交为
[`09a2ca9355cd`](https://github.com/chrisjack007/IncFinder_MVP_GitHub/commit/09a2ca9355cd17375b6e78021f2abf1443c50207e8fbdcb2b7f3608a5325512e)。

[该提交的自动化回归](https://github.com/chrisjack007/IncFinder_MVP_GitHub/actions/runs/51711363155/job/159856072153)
通过682项测试。真实模型验收单独进行。

| 模式 | 每轮全量记录数 | 每轮总碱基数（bp） | 全量运行 |
|---|---:|---:|---|
| `direct` | 200,095 | 986,681,057 | 独立运行两次 |
| `weighted` | 9,384 | 1,027,861,709 | 独立运行两次 |

每种模式另完成两次128条工程样例运行和一次代表性子集运行。

共尝试11次，首次 `weighted` 工程样例因文件描述符不足退出，
临时调高文件描述符软上限后补跑成功。

10份成功结果均通过独立核验。
工程样例和全量数据共形成4组同模式配对，
每组的主表字节、记录映射、特征与概率数值及缺失位置均一致。

项目维护者已独立完成维护演练。
历史结果回放与本次真实模型运行分开核验。

上述结论限于本次输入和环境，
跨环境可能存在数值差异。
分型准确率需另用独立真值评价。
