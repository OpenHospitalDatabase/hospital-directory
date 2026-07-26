# OHDB Hospital Directory

OpenHospitalDatabase（简称 OHDB）的首个项目：维护可追溯、可持续更新的中国三级甲等医院基础目录，并提供查询 API 和基础查询页面。

> 当前状态：数据模型验证期。仓库中已有数据仍属于研究和清洗工作成果，尚未完成来源授权和发布质量审核，不应直接视为公开数据发布版。

## 项目边界

本仓库负责：

- 医院、院区、别名、行政区划和官方渠道等基础目录数据；
- 原始来源快照、字段清洗、名称归一和人工审核流水线；
- 稳定核心字段与可扩展字段的 Schema；
- 面向公众的只读查询 API；
- 基础医院检索和详情页面。

本仓库不负责：

- 患者、就诊、检查、用药等个人健康数据；
- 专病数据集的通用 Schema，这部分进入独立仓库 `disease-dataset-schemas`；
- 家庭健康管理和可穿戴设备接入，这部分进入独立仓库 `familycare`；
- 病例数据维护，这部分未来进入独立仓库 `clinical-cases`，且必须先完成脱敏、授权和伦理治理。

## 目录

```text
.
├── apps/
│   ├── api/                 # API 启动与边界说明
│   └── web/                 # shadcn 医院字典维护工作台
├── data/
│   ├── raw/                 # 原始抓取，仅本地保存，不提交
│   ├── working/             # 清洗和人工复核中间数据，不提交
│   ├── curated/             # 待发布审核的数据，不自动提交
│   ├── releases/            # 通过授权与质量检查的公开发布物
│   └── templates/           # 数据维护模板
├── pipelines/
│   └── legacy/              # 现有采集和清洗脚本，待模块化
├── schema/
│   ├── json/                # 交换和发布数据 Schema
│   └── postgresql/          # 数据库迁移基线
├── openapi/                 # 对外 API 契约
├── docs/
│   ├── product/             # 产品范围
│   ├── architecture/        # 系统和数据架构
│   ├── governance/          # 来源、审核、发布和合规
│   ├── organization/        # OHDB 多仓库规划
│   └── research/            # 外部 API 与本体调研
└── archive/                 # 旧流程和历史产物，仅作追溯
```

## 核心设计

首版使用 PostgreSQL 的混合模型：

- 稳定且需要查询、排序、关联或约束的字段使用关系型列；
- 尚未稳定的扩展字段进入 `jsonb`；
- 外部来源返回内容完整保存在原始记录中；
- 重要字段的来源主张单独记录，便于冲突处理和人工审核；
- API 契约与数据库结构解耦，新增字段优先保持向后兼容。

实施入口：

- [系统架构](docs/architecture/overview.md)
- [核心数据模型](docs/architecture/data-model.md)
- [PostgreSQL 首版基线](schema/postgresql/001_core.sql)
- [PostgreSQL 样本导入与验收](schema/postgresql/README.md)
- [医院 JSON Schema](schema/json/hospital.schema.json)
- [OpenAPI 契约](openapi/openapi.yaml)
- [API 设计与 CRUD 语义](docs/architecture/api-design.md)
- [当前进度与后续路线](docs/project-status.md)
- [数据目录规则](data/README.md)
- [OHDB 多仓库规划](docs/organization/repository-map.md)

## 当前优先级

截至 2026-07-26，curated 工作簿已通过基础结构门禁：1,598 条记录、0 个阻断错误、5 个覆盖率警告；另已从 43 条带官方字段证据的记录中稳定生成 30 条内部标准化样本。

首个可重复验证的纵向切片已经完成：30 条样本可以从 Excel 生成标准 JSONL，转换为幂等 PostgreSQL seed，并在真实 PostgreSQL 中通过名称、别名、行政区划和来源追溯验收。

API 契约已进入 `v0.3`，FastAPI 服务和 shadcn 维护工作台已经覆盖完整纵向切片：
医院查询保持只读并使用独立 Bearer API Key 鉴权；内部维护提供管理员鉴权、服务密钥管理、来源证据、乐观并发、审计和软删除语义的 CRUD。北京 30 条样例已通过真实 PostgreSQL API 验收和浏览器端到端验收。

下一阶段优先级：

1. 建立行政区划代码映射；
2. 扩充北京以外、覆盖不同医院类型的官方来源样本；
3. 补充结构化院区及多来源冲突样本；
4. 建立正式 Release 与公共 API 的隔离读取边界；
5. 根据跨地区样本结果继续演进 Schema 和页面字段。

具体节奏见 [ROADMAP.md](ROADMAP.md)。

## 本地验证

项目使用 Python 3.10 或更高版本。创建虚拟环境并安装后运行：

```bash
python -m pip install -e ".[dev]"
python -m unittest discover -s tests -v
python -m ohdb_hospital_directory.audit
python -m ohdb_hospital_directory.sample
python -m ohdb_hospital_directory.postgres_seed
```

- 审计结果写入 `reports/curated-audit.json` 和 `reports/curated-audit.md`；
- 标准化样本写入被 Git 忽略的 `data/curated/samples/`；
- 样本生成时会逐条通过 `schema/json/hospital.schema.json` 校验；
- PostgreSQL seed 同样写入 `data/curated/samples/`，并使用稳定 ID 和自然键 upsert；
- 聚合样本摘要写入 `reports/official-source-sample.json`，不包含医院明细。

启动 API 与维护页面：

```powershell
$env:OHDB_DATABASE_URL = "<server-side PostgreSQL URL>"
$env:OHDB_ADMIN_API_KEY = "<local development key>"
$env:OHDB_API_KEY_PEPPER = "<server-side service key pepper>"
ohdb-api
```

```powershell
cd apps\web
pnpm install
pnpm dev
```

API 只从服务端环境读取数据库连接与密钥 pepper；Web 通过 Vite 代理访问 `/v1`，
不会直接连接 PostgreSQL，也不会读取服务端秘密。维护页面的“API 服务”模块提供
查询说明和 API Key 的生成、状态查看与吊销。详细说明见 [API 应用](apps/api/README.md) 和
[Web 应用](apps/web/README.md)。
