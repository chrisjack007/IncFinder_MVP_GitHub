# IncFinder 预测可靠性与过滤性能评价

**当前阶段为研究输入核查。** 六项核查已通过五项。第一轮 direct 的 200,095 条记录均完成预测，第二轮配对尚待核验。完成预测的记录数不能说明分型正确率。

[查看完整清单](../checklist.md) · [查阅 14 项资料](R1.5_consistency/table/inventory.csv) · [查看六项可行性判断](R1.6_feasibility/table/feasibility.csv)

## 研究问题

**Q1**　序列长度、预测的 Inc 类别及二者的交互关系能否解释预测可靠性？这些关系能否复现？过滤后性能改变多少？

**Q2**　在什么情况下报告的分型更可信？减少误报会同时损失多少正确分型、召回率和序列覆盖率？

评价依据是母序列经 MOB-SUITE 分型后按项目规则归一化的标签。模拟片段继承母序列标签。因此，研究衡量的是预测与该参考的一致性。片段自身是否包含相应分型证据，需要另外验证。

## 阅读顺序

| 要核实的内容 | 从这里开始 |
|---|---|
| 研究分支来自哪里，能公开哪些材料 | [P0 工作区与公开范围](P0_workspace/report/report.md) |
| 什么版本生成了已有结果 | [R1.1 软件、模型与阈值](R1.1_model_identity/report/report.md) |
| 片段如何分组，参考列如何对应预测列 | [R1.2 输入和标签](R1.2_reference_labels/report/report.md) |
| 第一轮核了什么，第二轮还缺什么 | [R1.3 预测结果](R1.3_prediction_results/report/report.md) |
| 为什么两层折外预测不能直接合并使用 | [R1.4 验证资料](R1.4_validation_data/report/report.md) |
| 如何追溯文件身份和核查深度 | [R1.5 资料对照](R1.5_consistency/report/report.md) |
| 哪些研究仍缺数据 | [R1.6 可行性判断](R1.6_feasibility/report/report.md) |

每项的 `report/report.md` 包含结论与操作流程，`report/report.csv` 提供同一核查记录的表格版。按 `data/index.csv` 中相对于该索引的路径打开表格。核查步骤保存在 `script/README.md`，流程图源码位于 `mermaid/workflow.mmd`。

## 复核示例

要了解第一轮分数矩阵的含义，先在 [R1.5 资料表](R1.5_consistency/table/inventory.csv) 找到 D10。该矩阵有 200,095 行、22 列，文件级摘要引用运行记录。再看 [R1.2 列定义](R1.2_reference_labels/table/columns.csv)。第一列是一级分数，余下 21 列按二级标签顺序排列。参考矩阵 D03 的最后一列才是显式空集指示。最后核对 [R1.3 双跑检查表](R1.3_prediction_results/table/verification.csv)，确认能否绑定为分析输入。

完整原件、逐条结果和访问地址不随本分支分发。持有原件者可按资料编号、文件名、字节数和 SHA-256 复核身份。仅凭公开的汇总表无法重新计算逐条性能。表中 `NA` 表示不适用、尚无值或尚未核实，原因见对应行的状态与说明。
