# IncFinder MVP 验收约定

候选版 `0.5.0rc2+rebuild.1` 面向 Linux / Python 3.12。`incfinder predict` 与 `python -m incfinder run` 共用 `pipeline.run`。两个入口的默认值、路径及退出码见[使用与迁移](usage.md)。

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

**真实模型验收待完成。** 使用冻结候选独立运行工程样例、代表性子集及承诺负载。T6 的 R/M/N 预期为 `direct` 6/6/3、`weighted` 6/7/5。还需核对有有效二级输出的工程样例。全量目标为 `direct` 200,095 条、986,681,057 bp 和 `weighted` 9,384 条、1,027,861,709 bp。预算明确后逐模式独立双跑，记录资源与重试成本，比较主表字节、特征、概率和缺失位置。历史回放、候选真实运行、本人维护演练和独立科学评价分别验收。
