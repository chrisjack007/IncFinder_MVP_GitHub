# 模型目录

本目录只随工程提供说明。运行前请阅读 [LICENSE](../LICENSE) 与 [第三方材料第 2、3、7 节](../THIRD_PARTY.md)。原许可中提到的分发清单属于原发行目录。本版根据 [资产清单](../config/assets.json) 核对文件，根据 [计算定义](../config/contract.json) 解释模型版本。

| 配置键 | 指向的目录 | 目录内应有的文件 |
|---|---|---|
| `nt_dir` | 如 `models/ntv3/` | 官方固定修订的权重、配置、分词文件、README 和 MODEL-LICENSE.md，共 7 件 |
| `rf_dir` | 如 `models/rf/` | 原发行的 stage1.joblib、stage2.joblib 两个完整文件 |

先确认来源、用途和取得资格。NTv3 由获准用户从官方取得，保留原许可及说明。RF 第二阶段的分卷须按原发行顺序完整合并并对照清单。不要加载来源不明的 joblib，不要将分卷、缓存、许可凭证或权重加入仓库。

还需设置 [vendor_dir](../vendor/README.md)。请参照 [配置示例](../config/local.example.json) 在仓库外准备配置，或使用本工程的 `config/local.json`。建议用绝对路径直接指向各文件所在目录。配置三键全缺时采用上述工程内路径及 `vendor/ntv3`。独立安装器按[现行分发清单](../config/model_delivery.json)核对，使用资格待核时拒绝安装与启用。操作见[标准版说明](../README.md)。离线使用已有合规材料时也应核对大小、SHA-256 和版本。向他人转交须另核相应权利。
