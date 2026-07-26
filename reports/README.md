# Quality reports

本目录保存可以公开审阅的聚合质量报告，不保存原始医院记录。

运行：

```bash
python -m ohdb_hospital_directory.audit
python -m ohdb_hospital_directory.sample
python -m ohdb_hospital_directory.postgres_seed
```

报告只证明当前 curated 文件通过了哪些结构门禁，不代表来源授权或所有字段质量已经达到公开发布标准。

`official-source-sample.json` 只保存内部标准样本的生成摘要，不包含医院明细。

`postgresql-sample-seed.json` 保存 PostgreSQL seed 的记录数、关系映射数量和哈希，不包含医院明细。

`postgresql-validation.json` 和 `postgresql-validation.md` 保存真实 PostgreSQL 环境的聚合验收结果；连接地址、账号和密码不会写入报告。
