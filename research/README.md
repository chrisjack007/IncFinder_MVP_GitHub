# IncFinder 预测可靠性与过滤性能评价

**[查看完整研究清单 1.1](../checklist.md)**　截至 2026-12-27，已签收 32/41 项，其中科学操作 25/34。科学实证已核 5/8 项，Q1 为 2/4，Q2 为 3/4。

本版将资料核查和后续研究的进度统一到一份清单。已有证据可用于历史分层描述和已完成的过滤对照。交互稳定性、独立适用范围和产品取舍仍待核实。

[七项阶段快照](../checklist_R1_20261225.md) · [资料对照表](R1.5_consistency/table/inventory.csv) · [可行性判断](R1.6_feasibility/table/feasibility.csv) · [工作记录](../projectprocess.md)

## 研究问题

**Q1**　序列长度、预测的 Inc 类别及二者的交互关系能否解释预测可靠性？这些关系能否复现？过滤后性能改变多少？

**Q2**　在什么情况下报告的分型更可信？减少误报会同时损失多少正确分型、召回率和序列覆盖率？

评价依据是母序列经 MOB-SUITE 分型后按项目规则归一化的标签。模拟片段继承母序列标签。因此，研究衡量的是预测与该参考的一致性。片段自身是否包含相应分型证据，需要另外验证。

[短片段与环境间 Inc 检出差异 · 研究方案](ecology_plan/report/report.md) · [决策与更新条件](ecology_plan/table/decisions.csv)

## 2026-12-25 资料核查阶段

**P0 已完成，R1 六项资料核查均已通过。** 两次 direct 全量运行分别通过独立核验，主表、行映射、分数和特征配对一致。研究只纳入第一轮的 200,095 条记录，第二轮用于复核。

[首版 c5a18b3](https://github.com/chrisjack007/IncFinder_MVP_GitHub/commit/c5a18b3ffec1a8f792997915907025ce04db55c6a345cb62e6cfd066a71e102d)保留配对前的状态。这一阶段只核对资料和重复运行的一致性，对 Q1、Q2 各自直接提供的实证为 0/4。后续成果见[现行清单](../checklist.md)。

### 七项报告导航

| 要核实的内容 | 从这里开始 |
|---|---|
| 研究分支来自哪里，能公开哪些材料 | [P0 工作区与公开范围](P0_workspace/report/report.md) |
| 什么版本生成了已有结果 | [R1.1 软件、模型与阈值](R1.1_model_identity/report/report.md) |
| 片段如何分组，参考列如何对应预测列 | [R1.2 输入和标签](R1.2_reference_labels/report/report.md) |
| 两轮怎样配对，为什么只纳入第一轮 | [R1.3 预测结果](R1.3_prediction_results/report/report.md) |
| 为什么两层折外预测不能直接合并使用 | [R1.4 验证资料](R1.4_validation_data/report/report.md) |
| 如何追溯文件身份和核查深度 | [R1.5 资料对照](R1.5_consistency/report/report.md) |
| 哪些研究仍缺数据 | [R1.6 可行性判断](R1.6_feasibility/report/report.md) |

每项的 `report/report.md` 包含结论与操作流程，`report/report.csv` 提供同一核查记录的表格版。按 `data/index.csv` 中相对于该索引的路径打开表格。核查步骤保存在 `script/README.md`，流程图源码位于 `mermaid/workflow.mmd`。

### 复核示例

要了解第一轮分数矩阵的含义，先在 [R1.5 资料表](R1.5_consistency/table/inventory.csv) 找到 D10。该矩阵有 200,095 行、22 列，文件级摘要引用运行记录。再看 [R1.2 列定义](R1.2_reference_labels/table/columns.csv)。第一列是一级分数，余下 21 列按二级标签顺序排列。参考矩阵 D03 的最后一列才是显式空集指示。最后核对 [R1.3 双跑检查表](R1.3_prediction_results/table/verification.csv)，核实两轮配对结果和第一轮的纳入依据。

完整原件、逐条结果和访问地址不随本分支分发。持有原件者可按资料编号、文件名、字节数和 SHA-256 复核身份。仅凭公开的汇总表无法重新计算逐条性能。表中 `NA` 表示不适用、尚无值或尚未核实，原因见对应行的状态与说明。
