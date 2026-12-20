# NTv3 配套源码

本工程不附带这些上游文件。请先阅读 [LICENSE](../LICENSE) 和 [第三方材料第 2 节](../THIRD_PARTY.md)，取得 Hugging Face 官方仓库的访问资格，核实适用条款和用途。四份源码必须自行准备。默认安装、离线导入和重试都不会联网探测或下载这些文件。

## 取得和放置原件

从 `InstaDeepAI/ntv3_base_model` 取得分发清单 `sources.vendor.revision` 指定修订的以下四份文件。`vendor_dir` 应直接指向包含这些原件的目录。默认布局如下。

```text
vendor/ntv3/
├── __init__.py
├── configuration_ntv3_pretrained.py
├── modeling_ntv3_pretrained.py
└── tokenization_ntv3.py
```

计算定义 `encode.source` 中的 `0ecff363…` 记录原计算修订。分发清单中的 `27682ed2…` 指定获取修订。完整编号见第三方材料说明。两个修订仅核实上述四件原件内容一致，不能推及整个仓库或许可范围。

模型加载时可能执行这些文件中的代码。保留原名和原始字节，不转换换行符。对照[资产清单](../config/assets.json)逐件复核来源、大小及 SHA-256。缺件或摘要不符时，请从指定修订重新取得合格原件，不要用其他版本代替或绕过校验。

## 使用边界

按[模型目录说明](../models/README.md)一并准备权重。可在原地核验，或将四份原件放入自备离线来源根目录的 `vendor/ntv3/`，与其他材料一同导入。操作见[标准版说明](../README.md)。

技术登记不能证明取得再分发权。不得将另一 GitHub 仓库的代码许可直接套用于这四份 Hugging Face 文件。请勿把上游源码副本或修改版随工程提交。转交、镜像或另行分发前须单独核实适用许可。
