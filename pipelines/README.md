# Data pipelines

目标流水线统一为：

```text
collect → normalize → review → curate → validate → release
```

每个阶段应满足：

- 输入和输出路径显式；
- 重复运行结果一致；
- 不原地覆盖原始数据；
- 记录代码版本、来源和运行时间；
- 失败时保留可诊断日志，但日志不进入公开仓库；
- 发布阶段不访问外部网络，只消费已审核的 `curated` 数据。

`legacy/` 保存重构前的脚本。它们仍可用于追溯现有 Excel 的生成过程，但默认路径和模块边界正在迁移，不应直接作为公共 CLI 契约。
