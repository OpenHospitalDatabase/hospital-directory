# Legacy pipelines

这些脚本是现有 Excel 和抓取数据的生成逻辑，已经迁移到新的数据目录：

- 原始抓取：`data/raw/`
- 清洗与人工复核：`data/working/`
- 待发布数据：`data/curated/`

脚本尚未形成稳定公共 CLI。当前仅保证模块能够被 Python 编译，实际运行前仍应确认输入文件、来源授权和网络采集规则。

后续迁移时按 `collect`、`normalize`、`review`、`curate`、`validate`、`release` 拆分模块，并为每个阶段补充最小样本测试。
