# IncFinder MVP · GitHub 标准版

本地 Linux 命令行工程，支持 direct 整条评分和 weighted 全长加权。输入为 FASTA、FASTQ 及其 gzip 文件。先看 `sequence_results.csv`，再通过 `run.json` 和 `details/` 核查。训练、批次级续跑和集群调度均不在本版内。

## 工作目录和环境

在工程根目录执行下列 Bash 命令。参考环境为 WSL Ubuntu 和 Python 3.12.15，使用名为 `IncFinder_Reconstruct` 的 Conda 环境。已有合格环境可直接激活。新机器可参考 `environment.yml`，该文件描述本次使用的 Linux CUDA 组合。`requirements.txt` 列出直接依赖，不能单独保证 CUDA 构建或数学库一致。更换环境时先核对版本和设备，再做相同输入回归。

```bash
conda activate IncFinder_Reconstruct
python scripts/cli.py --help
python -m pytest -p no:cacheprovider -q tests
```

在没有外部模型的情况下，可以先用这两条命令检查文件和零单位分支。后一条应交付 2 行、38 列和 3 个文件。

```bash
python scripts/cli.py step read \
  --input examples/Q0.fastq \
  --row-index 1
python scripts/cli.py run \
  --input examples/Z.fasta \
  --mode weighted
```

## 模型准备

**当前公开版尚未开放模型登记和依赖模型的计算。** 可以直接查看帮助、运行隔离测试和上面的无模型示例，无需下载模型。即使已有完整文件，`--check` 也会因当前版本的使用限制提示 `Usage not approved` 并返回 1。登录上游仓库不会改变这一结果。请保留原件和校验信息。

### 获取模型

使用前请阅读 [LICENSE](LICENSE) 和 [第三方材料说明](THIRD_PARTY.md)。仓库提供程序和[分发清单](config/model_delivery.json)，不包含模型权重或 NTv3 配套源码。

1. 按 [NTv3 权重仓库](https://huggingface.co/InstaDeepAI/NTv3_650M_pre) 和 [配套源码仓库](https://huggingface.co/InstaDeepAI/ntv3_base_model) 各自的要求申请访问，阅读适用条款。按清单中的固定修订获取文件。
2. 两份 RF 权重取自 [IncFinder 原发行页](https://github.com/chrisjack007/IncFinder_showcase/releases/tag/v0.5.0rc2)。已有完整文件时优先复用。目录布局见[权重说明](models/README.md)和[源码说明](vendor/README.md)。
3. 配置好目录后执行下方只读检查。模型使用须符合适用许可，向他人提供副本或服务前须另行核实相应权利。

### 选择目录并先检查

`--config FILE` 优先，其次为工程的 `config/local.json`。均未提供时使用工程内路径。只选整份配置，显式文件不存在、字段重复、三键不齐或解析错误都会停止。三个模型键全缺时使用下表默认目录。外置目录可分别指向三个位置，必须属于同一版本。参照 [配置示例](config/local.example.json) 在仓库外准备设置，下文的 `SETTINGS` 表示该文件的绝对路径。安装与业务使用同一配置，不写回用户文件。命令路径按启动目录解析，配置内相对路径按工程根解析。外部位置请直接用绝对路径。使用仅含清单文件的独立目录，不接受链接、重叠目标或未登记文件。

```bash
python tools/model_install.py --help
python tools/model_install.py --check
python tools/model_install.py \
  --config "$SETTINGS" \
  --check
```

`--check` 只检查兼容性、资产字节和使用状态，不联网、不加载、不写文件或启用。缺件、损坏或当前版本不允许使用时返回 1。它不验证业务运行结果，后者使用 `scripts/cli.py verify`。核查可读取约 27.36 GB。下面的配置也适用于正式运行。

### 安装与复用方式

下表和安装示例仅适用于已允许使用相应模型的部署。请选择一种方式。安装器与业务入口独立，预测不会自动下载模型。

| 操作 | 请求及结果 |
|---|---|
| 首次安装 | 无参。优先复用合格文件，仅缺件才从固定官方来源取得 |
| 外置或共享 | 指定 `--config`，每个工程分别核验和登记 |
| 原地复用 | 裸 `--offline`。已有完整合法集合可无旧回执登记。禁止联网和模型写入 |
| 只读材料导入 | `--offline DIR`。从 DIR 下的标准三目录按需导入，目标另由配置确定。同址免复制，缺件或损坏不回退到网络 |
| 只读检查 | `--check`，与两种离线形式互斥 |
| 中断恢复 | 修复问题后重跑原命令，保留原配置、目标、来源和联网策略 |

```bash
python tools/model_install.py
python tools/model_install.py \
  --config "$SETTINGS"
python tools/model_install.py \
  --offline
python tools/model_install.py \
  --offline /data/IncFinder_Offline/0.5.0rc2
```

两种离线形式也可各加 `--config "$SETTINGS"`。上游需要授权时，只有使用者按官方要求完成访问手续后，联网取件才可由使用者的环境向 Hugging Face 提供 `HF_TOKEN`。不要将凭据传入命令参数、配置、报告或仓库。严禁加载来历不明的 joblib 或实现文件。只采用合法来源的原件，禁止自行转交未获许可的材料。

`config/assets.json` 固定 13 件外部资产及项目阈值。`config/contract.json` 保留历史计算修订。分发清单单列官方取得修订，两者只在所用四件上核实内容一致。RF 第一件为整件，第二件按 001 至 022 逐卷核验、拼接，并再次核对最终摘要。空缓存在线安装同盘至少预留 50,220,378,528 字节及临时空间，包含保留的分卷。离线整件导入另计来源和目标空间。缓存位于各目标的 `.incfinder-cache/`。数据中断后只有来源、偏移、已收摘要、强 ETag 和响应区间吻合才续传，否则重新取得该件。已存在的异版或损坏目标会被保护，请改用新的空版本目录，保留旧目录供核查。

成功返回 0，失败返回 1，参数错误返回 2。安装或复用在当前工程的 `.install/receipts/` 留独立记录。无法写回执时看终端错误，原有合格文件继续可用，新文件不会启用。保持缓存和未完成标记，排除故障后重跑原命令。每次重新登记有新编号，有匹配记录才关联上次尝试。回执含本机位置，勿公开。纯检查、帮助和参数错误无回执。项目或目录移动后重新核验登记。加载前再次核对使用条件、登记记录、文件大小和 SHA-256。请保护工程、回执和模型目录的写权限。

### 配置键

| 键 | 含义 |
|---|---|
| nt_dir、vendor_dir、rf_dir | 依次直接包含 7 件 NTv3 模型文件（`models/ntv3`）、4 件配套源码（`vendor/ntv3`）、`models/rf` 下的 stage1.joblib 与 stage2.joblib 的目录。阈值使用工程内的 config/thresholds.tsv |
| run_root | 输出根目录，默认 runs。配置中的相对目录以工程根为准，命令行的相对输入和输出路径以启动目录为准 |
| device、batch_size | cpu 或 cuda，正整数为同时编码的上限，缺省 cpu 和 1。相同补齐宽度的单位允许合批 |
| threads、rf_block、max_batch_bases | PyTorch 主机线程数、RF 分块行数、编码批次碱基预算。缺省 4、512、10112。单个单位独立成批时仍会尝试计算，资源不足会停止 |

参考环境使用 CUDA 12.9、禁用 TF32，本地 12 GiB 显存、约 46 GiB WSL 可见内存。第二阶段权重约 22.86 GB，加载和预测会用到更多主机内存。整卡占用、进程 RSS 和框架显存不能相互替代。后台重定向 stderr 可留日志。结果目录不自动增加日志文件。模型只从本地读，命令执行时不需要旧工程或教学版。

进度中的速度取本阶段最近约 60 秒的工作量差和时间差。稀疏更新保留窗口前沿的一个样本，实际间隔见 `window`。阶段切换后重新采样。编码和预测分别显示实际批量、units/s 和 bp/s，两段预测的分母分别为全部计划单位数和实际通过第一段门控的单位数。观测不足、总量未知或零工作量时 ETA 可为 NA。交互终端最快每秒刷新一次，后台每分钟追加摘要，阶段切换即时输出。资源每 2 或 5 秒采样一次，取不到的值记为 NA。累计有效时间不含恢复前的等待。

## 登记成功后运行

以下示例说明完成模型登记后的预期结果。配置在默认位置时可以省去 `--config`。每次以终端 JSON 的 `directory` 为准。`--out-dir` 指向输出根，不能直接指向已有交付目录。示例中的 T6 有 6 条记录，含同名、重复内容、短序列和全 N。direct 的映射和特征分别为 6、3 行，weighted 为 7、5 行。两份主表均为 6 行，按输入顺序保留。

```bash
python scripts/cli.py run \
  --input examples/T6.fasta \
  --mode direct \
  --config "$SETTINGS"
python scripts/cli.py run \
  --input examples/T6.fasta \
  --mode weighted \
  --config "$SETTINGS"
```

把第二条命令返回的目录作为下文的 `RESULT`。默认正式结果位于 `results/<run_id>/`，有就绪单位时共 8 件。主表、回执、映射、特征组三件、预测组两件均必需。只在实际汇总时可加 `--export record-results` 生成 `record_results.jsonl`。仅在 weighted 实际准备时可选 `--export fragments`。两个导出可一起使用。片段文件不参与下一步输入。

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

## 结果解释和核对

- `row_index` 从 0 开始，同名和相同内容照常独立计算。单位编号含原始位置和从 1 开始的片段号。坐标两端包含。仅 ready 分配连续的 feature_index，重复内容仍有独立行。映射为 13 列，索引 4 列，矩阵为 N×1536 的 float32，概率包含七个按特征行对齐的数组。禁止依赖 ID 去重或仅比较文件名。
- 读取支持折行、gzip、大小写和缺标题。FASTQ 的质量总长须与序列一致。边界损坏停止整次运行。已知空为 0，可靠定位但序列无法解码时跳过，长度记未知。原始标题或 ID 中的 NA 仍是原文。
- `status=predicted` 且无正式命中时结果为 Inc Unclassified，查看 gate_pass 区分未过门控和通过后无命中。后者单位状态为 Inc_no_call。其余状态 skipped、unscoreable、incomplete、failed 的正式三格为 NA。全 N 不属于计算失败。已知空列表写空字段，未知或不适用写 NA。多标签按固定列序用半角分号连接。候选和不完整证据不增加正式计数。
- weighted 保持全长分母。仅在全长门控通过且完整时报告 21 个分数。direct 对应列为 NA。CSV 采用 UTF-8 BOM，有限浮点按 binary64 最短可回读十进制写出。不要根据电子表格显示位数重新判定。表头及固定顺序见 [计算定义](config/contract.json)。
- 异常检查可以在已有结果上运行 `verify` 并选取未生成的阶段，预期返回 12。回执能核对登记与实际文件，无法独自证明整套材料未被替换。需要独立归档外部摘要。

能定位到单个单位的无效概率或明确的单位错误会记入 `prediction.json` 的 `failures`。已有的第一阶段概率及门控保留，未知标签保留缺失。其他单位继续计算。整条没有有效结论时标为 failed，有有效片段但不完整时标为 incomplete。若全部计划单位失败，或出现共享模型错误、缺少正常对照且无法归因的模型异常，返回 30，停止发布。可查 `.work` 内已完成的阶段和失败记录。

## 维护和来源

唯一业务命令入口为 [cli.py](scripts/cli.py)。在 VS Code 的 WSL 窗口使用本项目解释器，选择该入口和对应 step，在业务函数内放断点。独立函数测试直接导入模块。外部模型、真实数据、私有配置、运行结果与本地核查记录不纳入源码分发。随附文件均为人工合成测试材料，不能据此判断真实样本上的性能。详见 [许可原文](LICENSE) 和 [来源与修改](THIRD_PARTY.md)。
