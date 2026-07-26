# PostgreSQL 模型与样本验收

`001_core.sql` 是医院目录的首版关系模型。当前目标运行环境为 PostgreSQL 15 或更高版本，并依赖：

- `pgcrypto`：生成 UUID；
- `pg_trgm`：医院名称和别名模糊检索。

## 生成内部样本 seed

先生成经过 JSON Schema 校验的 30 条样本，再生成幂等 SQL：

```bash
python -m ohdb_hospital_directory.sample
python -m ohdb_hospital_directory.postgres_seed
```

生成的 SQL 位于：

```text
data/curated/samples/beijing-official-30.postgresql.sql
```

该文件包含内部医院样本，受 Git 忽略规则保护，不应作为公开数据提交。

## 在 PostgreSQL 中验收

建议使用空白或一次性数据库。按顺序执行：

```bash
psql "$DATABASE_URL" -f schema/postgresql/001_core.sql
psql "$DATABASE_URL" -f schema/postgresql/002_admin_mutations.sql
psql "$DATABASE_URL" -f data/curated/samples/beijing-official-30.postgresql.sql
psql "$DATABASE_URL" -f schema/postgresql/acceptance/001_beijing_sample.sql
psql "$DATABASE_URL" -f schema/postgresql/acceptance/002_admin_mutations.sql
```

验收脚本检查：

- 30 家医院和 30 条来源记录均已落库；
- 登记号无重复；
- 行政区划筛选结果正确；
- 每家医院都有字段级来源主张；
- 标准名称搜索和别名搜索均能命中；
- 样本实际覆盖别名和官网渠道关系。
- 乐观更新只接受当前版本，过期版本不会覆盖数据；
- 软删除和审计事件可以在同一事务中完成。

`002_admin_mutations.sql` 的验收修改最终会整体回滚，不会改变样本记录。

seed 使用稳定 UUID 与自然键 upsert，可以重复执行而不重复创建相同事实。它不会删除数据库中不再出现在样本里的旧记录，因此正式同步流程仍需单独设计失效和撤回规则。

首轮真实数据库验收已于 2026-07-26 在隔离开发数据库中完成，核心迁移、首次导入、幂等复跑和查询验收均通过。聚合结果见 `../../reports/postgresql-validation.md`。

## 证据类型

当前北京样本来自 curated 工作簿中的字段级来源注释，没有保留原始网页响应。因此写入 `source_records` 时使用：

```text
capture_kind = derived_evidence
```

只有完整保留来源响应、且未经过字段重组的载荷才可以标记为 `verbatim`。
