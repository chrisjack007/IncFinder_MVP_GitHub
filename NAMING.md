# 新增研究材料的 Inc 分型命名

从本规范合入 `research/reliability` 的提交起，新表格、图注、教程和报告使用 **`Inc Unclassified`**，中间一个半角空格。旧文件及其回执保持原样。通过 Git 查看本页的首次提交和合并记录即可定位生效版本。

## 先辨认字段

| 字段 | 使用规范名称的条件 | 必须保留的区别 |
|---|---|---|
| 研究表 `ref_status` | 已按原字典确认参考在 21 类内显式为空，且与阳性列无冲突 | 缺失映射、未知编码、没有显式标记的全零向量和冲突均须单列 |
| 预测主表 `result` | `status=predicted` 且 `predicted_label_count=0` | 保留 `gate_pass` 和候选证据。跳过、无法评分、不完整和失败不归入此类 |

例如，参考列为空集，预测仍可报出标签。反过来，参考有标签而预测无正式命中也可能发生。请在图表中写清“参考”或“预测”。两者都不能单独证明生物学阴性。规范名称不计入 21 类正式标签。

## 从旧数据生成新表

历史参考字典使用 `No_Inc`。遇到 `NO_Inc` 时，必须先根据该来源字典确认含义，大小写本身不能充当证据。 <!-- naming: history -->

先按原字典核对列序、行键、冲突和原始摘要。仅在写出新表时调用 [reference_status_for_output](tools/research_naming.py)。从仓库根目录导入即可，示例中的 `row` 是一条完成验证的研究记录。

```python
from tools.research_naming import reference_status_for_output

exported = dict(row, ref_status=reference_status_for_output(row["ref_status"]))
```

仅在确认大写旧码的来源和含义后传入 `uppercase_verified=True`。函数只处理单个参考状态，不解析原始多标签列表，也不根据预测值推断参考。保留原表、旧字典和历史脚本的版本。在独立目录写入新结果，核对行序、其他列和计数，再记录输入、输出摘要和代码提交。

## 提交前检查

在仓库根目录运行。需要 Python 3.12 和 Git，无需模型或其他 Python 包。

检查已经暂存的内容。未暂存和未跟踪的文件不在范围内。

```bash
python tools/check_naming.py
```

检查本地新生成的 UTF-8 文本或 gzip 表格。将示例路径换成本次新文件，可一次传入多份。检查只读，不打印原始行，不上传文件。

```bash
python tools/check_naming.py \
  --files \
  local_private/new_report.csv.gz
```

检查整个提交范围。将起点换成此次变更之前的提交。

```bash
python tools/check_naming.py \
  --base e2014242da40 \
  --head HEAD
```

验证命名转换与检查器。

```bash
python -B -m unittest discover \
  -s tests \
  -p test_naming.py \
  -v
```

## 如何解读检查结果

退出码 0 表示通过，1 表示发现旧写法或受保护文件发生变化，2 表示检查未完成。发现问题时先查看路径和行号，逐处判断字段用途。不要对原始文件做全局替换。

- [研究分支工作流](.github/workflows/research-naming.yml) 对目标为研究分支的 PR 检查合并预览相对基线的差异，对推送检查推送前后的差异。它不扫描被 Git 忽略的本地私有区。发布前对新生成的私有表另用 `--files`。
- Git 检查针对新增文本行中的两种旧写法和带下划线的非规范拼写。既有 R1.2 报告、方法说明、分组表和列映射表受保护。原文件不可修改、删除或改名。需要补充说明时另建新文件。
- 原始名称只在确需核对来源时引用。Markdown 原文引用在同一行末写 `<!-- naming: history -->`，并在正文注明来源和理由。兼容常量、检查表达式及测试样例的例外分别限定在指定模块的标注行。CSV 数据行不允许例外。
- Git 对发生变化的 `.csv.gz`、`.tsv.gz` 和 `.txt.gz` 检查压缩包内的整份文本。整表检查会跳过原始 `record_id`、`header` 和 `parent_id` 列。普通 Git 文本差异按行检查，若命中原始标识，请复核来源，勿改写标识。
- 文本检查不能检验图片、其他二进制内容或动态拼接的输出，也不能代替参考字典及统计一致性核对。
