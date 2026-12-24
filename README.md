# IncFinder 预测可靠性与过滤性能评价

[研究入口](research/README.md) · [完整清单](checklist.md) · [资料对照表](research/R1.5_consistency/table/inventory.csv) · [研究可行性](research/R1.6_feasibility/report/report.md)

本分支用于研究 IncFinder 预测与母序列 MOB-SUITE 参考分型的一致性。研究代码起点与生成既有预测的候选版本分别记录。下方保留上游软件使用说明。

---

# IncFinder MVP · GitHub 标准版

本地 Linux 命令行工程，支持 direct 整条评分和 weighted 全长加权。输入为 FASTA、FASTQ 及其 gzip 文件。先看 `sequence_results.csv`，再通过 `run.json` 和 `details/` 核查。训练、批次级续跑和集群调度均不在本版内。

## 工作目录和环境

在工程根目录执行下列 Bash 命令。参考环境为 WSL Ubuntu 和 Python 3.12.15，使用名为 `IncFinder_Reconstruct` 的 Conda 环境。已有合格环境可直接激活。新机器可参考 `environment.yml`，该文件描述本次使用的 Linux CUDA 组合。`requirements.txt` 列出直接依赖，不能单独保证 CUDA 构建或数学库一致。更换环境时先核对版本和设备，再做相同输入回归。

```bash
# 首次使用且尚无该环境时，先执行 conda env create -f environment.yml
conda activate IncFinder_Reconstruct
python scripts/cli.py --help
python -m pytest -p no:cacheprovider -q tests
```

## 模型准备

**先自行准备 7 个 NTv3 模型文件和 4 份配套源码。** 安装器可以从原发行页补齐两份 RF 权重。已有全部 13 件外部文件时，可以直接离线登记。业务命令不会下载模型。

### 默认目录

先按[获取文件](#获取文件)准备完整材料。默认目录和工程内配置直接使用以下命令。检查未就绪时先看缺件信息。以下登记只适用于文件已经完整的情况。

```bash
python tools/model_install.py --offline
python tools/model_install.py --check
```

## 运行与核验

在项目根目录运行。`--out-dir` 指定输出根目录。将命令返回的 JSON 保存到 Bash 变量，成功后提取本次的 `directory`。只在核验通过后查看主表。

```bash
INPUT=examples/T6.fasta
if RUN=$(python scripts/cli.py run \
  --input "$INPUT" \
  --mode weighted \
  --out-dir runs); then
  RESULT=$(python -c 'import json,sys; print(json.load(sys.stdin)["directory"])' <<< "$RUN") &&
  python scripts/cli.py verify \
    --source "$RESULT" \
    --input "$INPUT" &&
  printf '%s\n' "$RESULT/sequence_results.csv"
fi
```

T6 应有 6 条记录、38 列，weighted 对应 7 行映射、5 个计算单位。改用 `--mode direct` 时为 6 行映射、3 个计算单位。先核对 COMPLETE 和记录数，再看[结果解释](#结果解释和核对)。需要同时核对覆盖量时，可用 `python tools/check_run.py --source "$RESULT" --input "$INPUT"`。G 是过门数，V 是有效二级输出数，V 为零也可能正常交付。累计时间包含先前已完成的工作，缺测资源显示为 null。

### 外置配置

只在使用工程外配置时，先把 `SETTINGS` 设为文件绝对路径。登记、检查和运行使用同一份配置，不能传空字符串。运行时在上例的 `--mode weighted` 后添加一行 `--config "$SETTINGS"` 并保留续行符。核验仍使用实际输出目录和原输入。

### 中断后继续

确认是同一次未完成的正式运行，将 `WORK` 指向它的 `.work/<run_id>`。默认配置用 `python scripts/cli.py resume --source "$WORK"`。外置配置和迁移见[高级说明](#中断恢复与迁移)。

## 结果解释和核对

- `row_index` 从 0 开始，同名和相同内容照常独立计算。单位编号含原始位置和从 1 开始的片段号。坐标两端包含。仅 ready 分配连续的 feature_index，重复内容仍有独立行。映射为 13 列，索引 4 列，矩阵为 N×1536 的 float32，概率包含七个按特征行对齐的数组。禁止依赖 ID 去重或仅比较文件名。
- 读取支持折行、gzip、大小写和缺标题。FASTQ 的质量总长须与序列一致。边界损坏停止整次运行。已知空为 0，可靠定位但序列无法解码时跳过，长度记未知。原始标题或 ID 中的 NA 仍是原文。
- `status=predicted` 且无正式命中时结果为 Inc Unclassified，查看 gate_pass 区分未过门控和通过后无命中。后者单位状态为 Inc_no_call。其余状态 skipped、unscoreable、incomplete、failed 的正式三格为 NA。全 N 不属于计算失败。已知空列表写空字段，未知或不适用写 NA。多标签按固定列序用半角分号连接。候选和不完整证据不增加正式计数。
- weighted 保持全长分母。仅在全长门控通过且完整时报告 21 个分数。direct 对应列为 NA。CSV 采用 UTF-8 BOM，有限浮点按 binary64 最短可回读十进制写出。不要根据电子表格显示位数重新判定。表头及固定顺序见 [计算定义](config/contract.json)。
- 异常检查可以在已有结果上运行 `verify` 并选取未生成的阶段，预期返回 12。回执能核对登记与实际文件，无法独自证明整套材料未被替换。需要独立归档外部摘要。

能定位到单个单位的无效概率或明确的单位错误会记入 `prediction.json` 的 `failures`。已有的第一阶段概率及门控保留，未知标签保留缺失。其他单位继续计算。整条没有有效结论时标为 failed，有有效片段但不完整时标为 incomplete。若全部计划单位失败，或出现共享模型错误、缺少正常对照且无法归因的模型异常，返回 30，停止发布。可查 `.work` 内已完成的阶段和失败记录。

## 准备材料和离线练习

在没有外部模型的情况下，可以先用这两条命令检查文件和零单位分支。后一条应交付 2 行、38 列和 3 个文件。

```bash
python scripts/cli.py step read \
  --input examples/Q0.fastq \
  --row-index 1
python scripts/cli.py run \
  --input examples/Z.fasta \
  --mode weighted
```

### 获取文件

使用前请阅读 [LICENSE](LICENSE) 和 [第三方材料说明](THIRD_PARTY.md)。请分别按两个 Hugging Face 仓库的要求取得访问资格，核实适用条款和用途。项目不随源码分发模型及上游实现。安装器只核对技术条件，不代办授权或要求再次接受上游许可。向他人转交、建立镜像、提供对外服务或商用前须另行核实权利。

| 材料与官方来源 | 默认目录 | 准备方式 |
|---|---|---|
| [NTv3 权重及随附文件](https://huggingface.co/InstaDeepAI/NTv3_650M_pre) | `models/ntv3/` | 自行取得固定修订的 7 件原件。本版未开放自动下载 |
| [NTv3 配套源码](https://huggingface.co/InstaDeepAI/ntv3_base_model) | `vendor/ntv3/` | 自行取得固定修订的 4 份原件。安装器在任何模式下都不会联网探测或下载这些文件 |
| [IncFinder RF 权重](https://github.com/chrisjack007/IncFinder_showcase/releases/tag/v0.5.0rc2) | `models/rf/` | 复用两份完整权重，或允许安装器按需从原发行页获取缺件 |

从[分发清单](config/model_delivery.json)查固定修订和发行标签，从 `config/assets.json` 查原始文件名、大小及 SHA-256。请按[权重说明](models/README.md)和[源码说明](vendor/README.md)放好文件，保留来源与许可文本。不要加载来历不明的源码或 joblib 文件。不要将凭据交给安装器、写入配置或放入仓库。

### 选择目录

使用上表默认位置时无需另建配置。外置模型可参照[配置示例](config/local.example.json)设置 `nt_dir`、`vendor_dir`、`rf_dir`，分别指向同一版本的三个专用目录。三个键须全给或全省略。不要使用链接、重叠路径或混入无关文件。

安装、检查与业务命令使用同一份配置。显式 `--config FILE` 优先，其次为工程的 `config/local.json`，两者都没有才用默认值。只选整份配置，指定文件缺失、重复字段、部分目录键或解析错误都会停止。安装器不写回配置。命令参数中的相对路径以启动目录为准，配置内的相对路径以工程根为准。工程外的目录请使用绝对路径。若使用外置配置，请先将下文的 `SETTINGS` 设为该配置文件的绝对路径。

### 安装或复用

用 `python tools/model_install.py --help` 查看说明。根据文件所在位置选择一种方式，以下示例互为替代。

**已有完整文件，原地登记。** 只核验目标目录，不联网、不复制、不写模型。首次登记不要求旧回执。

```bash
python tools/model_install.py \
  --offline
```

**从自备目录离线导入。** 将路径换成自己的材料根目录，目录下应有上表所列三个子目录。安装器先核对来源的全部 13 件，再按需复制到目标。同址免复制，来源缺损立即停止，离线模式不会转为联网。

```bash
python tools/model_install.py \
  --offline /data/IncFinder_Offline/0.5.0rc2
```

**只缺 RF 权重，允许联网补齐。** 安装器先核验自备文件，复用合格材料，只在缺少 RF 文件时按需从原发行页获取。若 NTv3 材料缺失，请先按提示补齐再重试。

```bash
python tools/model_install.py
```

三种方式都可加 `--config "$SETTINGS"` 选择目标。下面以外置目录原地登记为例。`--offline DIR` 指定的是材料来源，`--config` 选择的是目标配置。

```bash
python tools/model_install.py \
  --config "$SETTINGS" \
  --offline
```

### 只读检查与退出码

安装器核对 Python 3.12 和 `requirements.txt` 中的运行依赖版本（不含测试用的 pytest），不加载模型。回执仅在本机、当前系统用户和本工程目录下有效。换机器、换用户或复制工程后，请用自己的合规材料重新核验和登记。保留旧回执供追溯，旧格式不能用作新登记。

```bash
python tools/model_install.py --check
```

外置配置请改用下列命令。

```bash
python tools/model_install.py \
  --config "$SETTINGS" \
  --check
```

检查完整材料需读取约 27.36 GB，分别报告文件完整性、兼容性、本工程登记和技术就绪情况。`--check` 不联网、不加载、不交互、不写入、不启用，与两种 `--offline` 形式互斥。业务结果用 `scripts/cli.py verify` 核查。

| 退出码 | 含义和处理 |
|---|---|
| 0 | 安装或登记成功。纯检查返回 0 表示技术就绪，文件完整、兼容且登记有效，安装事务允许使用 |
| 1 | 安装失败，或检查未就绪、核查失败。**文件完整、兼容但未登记时也返回 1**。此时按上面的原地登记示例保留相同配置，登记后重新检查 |
| 2 | 参数用法错误。检查选项组合与所需路径 |

### 回执、重试与迁移

安装或复用时，每个工程在自己的 `.install/receipts/` 下保存技术回执。回执按工程阈值、7 个 NTv3 模型文件、4 份配套源码、2 份 RF 权重的顺序列出明细，区分来源允许的获取方式、实际传输、文件校验和启用结果。未发出网络请求时，不能从本机文件推断上游访问是否可用。帮助、参数错误和纯检查不生成回执。`run.json` 另记业务运行。回执含本机位置，请勿公开。

安装中断后保留 `.incfinder-cache/` 和事务标记 `.incfinder-pending`，修复原因后按原配置、来源和联网方式重跑原命令。只有来源、偏移、已收摘要、强 ETag 和响应区间匹配时才续传。每次尝试使用新编号，有依据才关联前一次。已损坏或版本不符的目标不会被覆盖，请保留原件，在新的专用目录准备正确版本。

若最终写回执失败，新文件不能启用。原有合格且已登记的模型仍可用。请核对写权限后按原命令重试，不要手工删除事务标记或用原地登记跳过失败步骤。加载前再次核实登记、版本、事务和所需文件的大小及摘要。

同一用户可在不同工程复用自己的合格文件，每个工程都须独立核验并登记。旧版回执、另一工程的回执或迁移前的记录均不能代替本次登记。更换机器时请重新核实适用条款和文件。不同用户应隔离工程、配置、模型和回执，本版不支持多人共用私人模型或共同写入工程。

### 配置键

| 键 | 含义 |
|---|---|
| nt_dir、vendor_dir、rf_dir | 依次直接包含 7 件 NTv3 模型文件（`models/ntv3`）、4 件配套源码（`vendor/ntv3`）、`models/rf` 下的 stage1.joblib 与 stage2.joblib 的目录。阈值使用工程内的 config/thresholds.tsv |
| run_root | 输出根目录，默认 runs。配置中的相对目录以工程根为准，命令行的相对输入和输出路径以启动目录为准 |
| device、batch_size | cpu 或 cuda，正整数为同时编码的上限，缺省 cpu 和 1。相同补齐宽度的单位允许合批 |
| threads、rf_block、max_batch_bases | PyTorch 主机线程数、RF 分块行数、编码批次碱基预算。缺省 4、512、10112。单个单位独立成批时仍会尝试计算，资源不足会停止 |

参考环境使用 CUDA 12.9、禁用 TF32，本地 12 GiB 显存、约 46 GiB WSL 可见内存。第二阶段权重约 22.86 GB，加载和预测会用到更多主机内存。整卡占用、进程 RSS 和框架显存不能相互替代。后台重定向 stderr 可留日志。结果目录不自动增加日志文件。模型只从本地读，命令执行时不需要旧工程或教学版。

进度中的速度取本阶段最近约 60 秒的工作量差和时间差。稀疏更新保留窗口前沿的一个样本，实际间隔见 `window`。阶段切换后重新采样。编码和预测分别显示实际批量、units/s 和 bp/s，两段预测的分母分别为全部计划单位数和实际通过第一段门控的单位数。观测不足、总量未知或零工作量时 ETA 可为 NA。交互终端最快每秒刷新一次，后台每分钟追加摘要，阶段切换即时输出。资源每 2 或 5 秒采样一次，取不到的值记为 NA。累计有效时间不含恢复前的等待。

## 高级用法

以下演示外置配置、复算和分步运行。使用默认配置时省略整组 `--config` 选项和相邻的续行符。

把上方正式运行返回的目录作为下文的 `RESULT`。默认正式结果位于 `results/<run_id>/`，有就绪单位时共 8 件。主表、回执、映射、特征组三件、预测组两件均必需。只在实际汇总时可加 `--export record-results` 生成 `record_results.jsonl`。仅在 weighted 实际准备时可选 `--export fragments`。两个导出可一起使用。片段文件不参与下一步输入。

```bash
python scripts/cli.py verify \
  --source "$RESULT"
python scripts/cli.py run \
  --source "$RESULT" \
  --from-stage aggregate \
  --export record-results \
  --config "$SETTINGS"
```

复算的起点可选 prepare、encode、predict、aggregate、write。新编号下完整复制受信上游，原目录只读。上例新增的正式目录有 9 件。只从 write 开始时，必须已有核验通过的 JSONL，本次不再导出该输入。写表直接核对来源、依赖、摘要、顺序、身份和状态，用同一明细逐行回读。只写表的正式结果仍为 8 件，零单位为 3 件。需要另做汇总时从 aggregate 开始。

## 分步练习

先 prepare。把返回的目录设为 `REVIEW`。同一次练习沿用同一个目录，direct 可把首次命令的模式改为 direct。read 仅预览，不代替 prepare 的全量预检。

```bash
python scripts/cli.py step prepare \
  --input examples/T6.fasta \
  --mode weighted \
  --config "$SETTINGS"
python scripts/cli.py step encode \
  --source "$REVIEW" \
  --config "$SETTINGS"
python scripts/cli.py step predict \
  --source "$REVIEW" \
  --config "$SETTINGS"
python scripts/cli.py step aggregate \
  --source "$REVIEW"
python scripts/cli.py step write \
  --source "$REVIEW"
python scripts/cli.py verify \
  --source "$REVIEW" \
  --scope write
```

正常累计 0、2、5、7、8、9 件。没有可计算单位时跳过 encode 和 predict，累计 0、2、3、4 件。练习必须保留汇总 JSONL。需要重新写表时可执行下例。

```bash
python scripts/cli.py step write \
  --source "$REVIEW" \
  --replace
```

练习写表保留 JSONL，完整时为 9 件，零单位为 4 件。每一步的实际资源条件和配置来源在 `run.json` 的 `stages` 中查阅。预测块大小以 `stages.predict.plan.rf_block` 和 `prediction.json` 的 `plan.rf_block` 为准。起始计划单独保留，修改本机设置不会改写已有上游回执。

已有练习产物必须显式指定 `--replace`，不再询问。成功替换当前组，保留可信上游并失效下游，内容相同也执行。换输入或模式另建练习。失败保留上一完整组。切换前检查原登记、常规文件、单一链接、大小及摘要。目录、链接、缺失或内容变化会阻止替换，用户笔记请使用结果清单之外的名称。若断电留下 `.committing`，应隔离该目录、保留备份并从可信副本恢复。不可直接删标记后混用。一个练习只在一台机器继续写。跨机应比对 run_id、revision 与 history。不同分支分别留存，无自动合并。

## 中断恢复与迁移

将原任务的 `.work/<run_id>` 目录作为 `WORK`。仅接续同一计划的完整阶段，未完成阶段重算。保留原环境和设备批量条件。若输入移位，可在需要原件的步骤加 `--input`。显式地址错误不回退。摘要针对原文件字节，重新压缩也会改变身份。未完成准备且没有可信输入摘要时返回 21，需另起运行。指定的文件不存在返回 10，已有身份与新字节不一致返回 20。

```bash
python scripts/cli.py resume \
  --source "$WORK" \
  --config "$SETTINGS"
```

只从 `write` 复算后若中断，保留来源正式目录及其中的 `record_results.jsonl`，对原 `.work` 目录使用上面的恢复命令。无论写表前中断，还是写完尚未发布，恢复均先锁定并核验来源，再用同一份明细核对进度和最终主表。新回执记录 `from_stage`，旧回执用已复用的汇总阶段和来源证据识别。缺证或损坏会停止恢复，原进度保留。可用的来源恢复后再续跑。若需要重新汇总，请另从 `aggregate` 发起复算。独立 `verify` 仍可只读核查已交付的默认结果，无须原始明细。

核查支持 `--scope all` 或任一产物阶段。默认只检查已登记材料，加 `--input` 可比对原件。终端状态 0 表示本次动作成功。分步或核验成功仍可能处于 INCOMPLETE。正式交付同时确认 COMPLETE、记录计数和独立核验。返回 1 表示内部错误，2 参数，10 原件，11 环境或配置，12 当前状态，20 一致性损坏，21 缺证，30 计算，31 资源，32 读写，40 目录忙。外部终止单列。分步不能跳过前置，两个模式均不支持在正式目录替换。每个动作和 step 均提供 `--help`。

## 维护和来源

唯一业务命令入口为 [cli.py](scripts/cli.py)。在 VS Code 的 WSL 窗口使用本项目解释器，选择该入口和对应 step，在业务函数内放断点。独立函数测试直接导入模块。外部模型、真实数据、私有配置、运行结果与本地核查记录不纳入源码分发。随附文件均为人工合成测试材料，不能据此判断真实样本上的性能。详见 [许可原文](LICENSE) 和 [来源与修改](THIRD_PARTY.md)。

## 开发回归

在工程根目录使用已安装依赖的 Bash 环境。日常修改先跑第一组。安装登记和传输改动还要跑第二组。两组均使用公开测试材料，网络用例仅连接本地回环服务。

```bash
python -m pytest -p no:cacheprovider -q tests/test_{contract,faults,management,revision}.py
python -m pytest -p no:cacheprovider -q tests/test_{installer,transfer,pub_v2}.py
```

完整回归用 `python -m pytest -p no:cacheprovider -q tests`。真实模型和规模验收需在获准的本地环境另做。不要把模型、运行回执、配置或科研数据加入提交。

### 教学版对照

业务逻辑先维护标准版。两个仓库各自独立运行，不互相导入。将 `TUTORIAL` 设为已检出的教学仓库根目录，执行 `python tools/compare_tutorial.py "$TUTORIAL"`。仅比对干净快照中已跟踪的脚本、工具、测试、配置、环境和示例。Python 比较语法树，其他文件逐字节比较。退出 0 表示一致，1 表示列出的差异待审核，2 表示未能核对。源码移动会产生预期差异，须另核实际结果。此命令不会同步文件。
