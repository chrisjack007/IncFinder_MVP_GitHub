# IncFinder 第三方材料、来源及修改声明

IncFinder MVP GitHub 标准版用于非商业科研。使用本软件前，请阅读项目根目录的 `LICENSE` 及所使用第三方材料的适用许可。

本文件记录软件及模型来源、许可依据和实质修改，不授予额外权利。

## 1. IncFinder 软件来源及许可

| 项目 | 内容 |
|---|---|
| 原项目 | [IncFinder_showcase](https://github.com/chrisjack007/IncFinder_showcase) |
| 版权声明 | Copyright 2026 the IncFinder contributors |
| 原发行版本 | `v0.5.0rc2-linux.21` |
| 原程序版本 | `0.5.0rc2.post22` |
| 模型版本 | `0.5.0rc2` |
| 计算基准提交 | `135b2b94fd6771185d54b64bdffbe6f2e4aef0dd` |
| 软件许可 | IncFinder non-commercial research software licence |

本工程保留原 IncFinder 的版权及许可声明。非商业科研用途下的软件使用、复制、学习、修改及再分发应遵守 `LICENSE`。商业使用需要另行获得授权。

## 2. NTv3 模型及配套源码

### 2.1 模型权重

NTv3 模型由 InstaDeep Ltd 提供，官方来源为 [InstaDeepAI/NTv3_650M_pre](https://huggingface.co/InstaDeepAI/NTv3_650M_pre)。

固定修订为 `5e6050bed864a5a8fb32481096bf555495316b31`。

模型适用 [InstaDeep Open Model Licence v1.0（April 2025）](https://instadeep.com/instadeep-open-model-licence/)。完整许可随官方模型资产提供，位于用户配置的 NTv3 模型目录中的 `MODEL-LICENSE.md`。

模型及其输出的使用须遵守该许可。商业用途需要另行获得许可，以服务形式提供模型输出不属于该许可所定义的非商业用途。

### 2.2 配套源码

官方来源为 [InstaDeepAI/ntv3_base_model](https://huggingface.co/InstaDeepAI/ntv3_base_model)。

| 用途 | 固定修订 |
|---|---|
| 原计算定义 | `0ecff3637f0d3ba5b686d1095083218157c2ca34` |
| 官方获取版本 | `27682ed2f537a4c4fcc356b6b8201e7dfceca602` |

两个修订中使用的以下四份源码内容一致。

- `__init__.py`
- `configuration_ntv3_pretrained.py`
- `modeling_ntv3_pretrained.py`
- `tokenization_ntv3.py`

InstaDeep 的 [nucleotide-transformer GitHub 仓库](https://github.com/instadeepai/nucleotide-transformer/blob/b8338effa8a07928c1565b778e0a06da431828c9/README.md#L221-L222) 将其仓库代码标注为 [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/)。该许可不能直接推定适用于上述 Hugging Face 配套源码。

本工程不附带、修改或再分发上述 NTv3 权重及配套源码。用户应自行从官方仓库取得访问资格和所需文件。

## 3. 两阶段随机森林模型

两阶段随机森林模型使用 NTv3 输出进行训练，沿用原 IncFinder 发布的两份权重。

- `stage1.joblib`
- `stage2.joblib`

原始来源为 [IncFinder v0.5.0rc2 Release](https://github.com/chrisjack007/IncFinder_showcase/releases/tag/v0.5.0rc2)。

依据 [IncFinder 原许可](https://github.com/chrisjack007/IncFinder_showcase/blob/046307df31d02dd5e66986f73f22bcad0b58eab7/NT_V3_650M_TSRF_SW/LICENSE)，两份权重按照 InstaDeep Open Model Licence v1.0 提供，涉及第 3(d) 条对模型输出衍生模型的规定。

本工程继续引用原始发布来源，不重新上传或随源码附带两份权重。加载前应核对文件来源及完整性，不得加载来源不明的 joblib 文件。

## 4. 第三方运行及测试依赖

本工程使用以下第三方软件。

| 用途 | 软件 |
|---|---|
| 运行环境 | Python |
| 数值计算 | NumPy、SciPy |
| 随机森林 | scikit-learn、joblib |
| 深度学习 | PyTorch |
| 模型及分词器 | Transformers、tokenizers、safetensors |
| 模型资源访问 | huggingface-hub |
| 版本及资源检查 | packaging、psutil |
| 自动化测试 | pytest |

直接依赖版本见 `requirements.txt`，参考运行环境见 `environment.yml`。

各项软件、CUDA 组件及传递依赖由相应项目维护者提供，适用各自随附的许可。具体版权及许可文本可在对应软件的官方仓库或安装目录中查阅。

本工程不打包第三方运行库及完整运行环境。

## 5. 示例及科研数据

除下述公开原件外，`examples/` 和 `tests/` 使用人工构造的序列、模拟矩阵及受控异常材料验证软件功能。

[酵母 2 μm 环状质粒 J01347.1](examples/J01347.1.fasta) 来自 [European Nucleotide Archive](https://www.ebi.ac.uk/ena/browser/view/J01347.1)，随附 [FASTA 原文](https://www.ebi.ac.uk/ena/browser/api/fasta/J01347.1)。序列长度 6,318 bp。保留数据库标题和登录号。请查阅 [EMBL-EBI 使用条款](https://www.ebi.ac.uk/about/terms-of-use/)及该记录的参考文献。该记录单独按来源条件使用，用于软件教学，不是模型训练标签。

本工程不包含私人科研样本、训练数据、原始训练标签或用户私人配置。原始数据分别遵守其来源条款。

合成数据测试及软件一致性测试不能用于证明真实样本上的敏感性、特异性或其他科学性能。

### T6 参考主表

[direct](examples/expected/direct/sequence_results.csv) 和 [weighted](examples/expected/weighted/sequence_results.csv) 是使用公开合成输入 [T6.fasta](inputs/T6.fasta) 和上述固定模型得到的两份静态输出。仅供非商业的软件复现与结果比对。它们不含模型、上游源码、私有样本或运行回执，也不构成独立真值。

请遵守 [InstaDeep Open Model Licence v1.0](https://instadeep.com/instadeep-open-model-licence/) 第 2(b)、3、4 条。输出的权属和非商业使用、分享限制依原条款处理。本工程的软件许可不扩展到这两份输出，不对其另行授权或再许可。请连同本说明保留来源和使用条件。

## 6. 本版实质修改

本工程在原 IncFinder 计算定义基础上进行了以下重构。

- 将命令行、公共功能、文件读取、序列编码、随机森林预测、模式控制和结果输出拆分为七个模块。
- 按原始记录位置建立身份，重复记录独立计算。
- 统一 direct 和 weighted 模式的文件结构及异常处理原则。
- 增加分步执行、运行恢复、结果核验及调试机制。
- 将最终结果整理为 38 列，分别保留正式判定、候选证据及不完整片段证据。
- 将软件源码、外部模型、用户配置和运行结果分开管理。
- 补充安装、配置、T6 双模式对照、自有输入和逐行追溯说明，增加上述两份合成示例的参考主表。

- NTv3 新任务编码默认选择 CUDA，保留显式 CPU 与恢复计划。增加 Linux 操作、真实公开记录教学与设备选择测试。

本工程保留原编码方法、分类阈值及标签顺序，未修改 NTv3 官方权重、四份配套源码及两份随机森林权重。

## 7. 模型获取、离线使用及再分发

用户应自行从官方来源获取所需模型，并在适用许可允许的范围内使用。

离线使用时，应保留合法取得的模型文件、许可文本及来源信息。资产身份、文件大小和 SHA-256 见 `config/assets.json`，计算定义见 `config/contract.json`。

本工程不提供 NTv3 公共镜像或包含上述第三方模型的公共离线安装包。

向其他人员提供模型副本、建立共享下载目录、重新打包、提供对外预测服务或开展商业使用前，应分别核实相应许可及授权。

再分发本工程的软件源码及文档时，应保留原版权和许可声明，标明实质修改，并履行适用的第三方告知义务。

## 本版入口和示例说明

本版增加完整预测命令、带输入名的输出目录和运行摘要，保留显式模式脚本。首页和[示例附录](examples/README.md)中的表格来自随版输入与指定模型的软件复现实测，按适用来源条件仅用于非商业教学与复核。输入的来源和权利各自保留，模型、配套源码和私人运行记录不随工程提供。
