# 项目进度与后续路线

最后更新：2026-07-26

## 项目目标

`hospital-directory` 是 OpenHospitalDatabase（OHDB）的首个领域仓库，用于：

- 维护可追溯的全国三甲医院基础信息；
- 提供稳定的 JSON Schema、PostgreSQL 模型和 OpenAPI 契约；
- 提供医院列表、筛选、详情和只读服务 API；
- 提供带来源证据、审计和并发保护的数据维护工作台；
- 验证数据从来源、整理、审核到发布的完整链路。

当前仓库仍处于开发验证阶段。北京样例用于模型和功能验收，不等同于已经完成
再分发授权的数据 Release。

## 当前完成情况

### 数据与治理

- curated 工作簿包含 1,598 条记录，当前质量门禁结果为 0 个阻断错误、
  5 个覆盖率警告；
- 可以从 43 条带官方字段证据的记录中稳定生成 30 条北京标准化样例；
- 已定义 raw、working、curated 和 releases 数据生命周期；
- 原始抓取、工作文件、curated 明细和历史归档默认被 Git 忽略；
- 已建立来源证据、字段主张、审核状态和再分发状态的基本规则；
- 已记录代码、文档和数据应分别确定许可证，正式许可证仍待项目所有者确认。

### Schema 与 PostgreSQL

- JSON Schema `v0.1` 已覆盖医院、院区、别名、渠道、来源和扩展字段；
- PostgreSQL 使用稳定核心列与 JSONB 扩展字段结合的混合模型；
- 已实现医院、院区、别名、渠道、来源快照、字段主张和审核关系；
- 已实现医院变更事件、记录版本、软删除和幂等创建支持；
- 已实现独立的服务 API Key 表，包括作用域、过期、最后使用和吊销状态；
- 北京样例可以确定性生成幂等 seed，并通过真实 PostgreSQL 验收。

### API

- OpenAPI 契约已进入 `v0.3`；
- `GET /v1/hospitals` 支持名称、行政区划、等级、游标和数量筛选；
- `GET /v1/hospitals/{hospitalId}` 返回医院详情、院区、渠道和来源；
- 服务查询使用独立的 Bearer API Key，当前作用域为 `hospitals:read`；
- Admin API 支持医院列表、详情、新增、编辑和软删除；
- Admin 写操作使用来源证据、变更原因、`ETag` / `If-Match` 和审计事件；
- Admin API 支持服务 API Key 的生成、元数据列表和吊销；
- 服务密钥明文仅返回一次，数据库只保存带服务端 pepper 的 SHA-256 哈希。

### Web 维护工作台

- 数据概览；
- 医院列表、关键词、区县和状态筛选；
- 医院详情、来源证据和扩展字段预览；
- 带证据的医院新增与编辑；
- 带确认、并发保护和变更原因的软删除；
- API 查询参数、cURL、响应示例和错误码说明；
- 服务 API Key 生成、一次性明文展示、复制、状态列表和吊销；
- 桌面和移动端响应式布局。

## 当前验证基线

| 检查项 | 当前结果 |
| --- | --- |
| Python 单元与契约测试 | 21 项通过 |
| OpenAPI 规范校验 | 通过 |
| PostgreSQL 迁移与验收 SQL | 通过 |
| 北京服务查询 | Bearer 鉴权后返回 30 条样例 |
| 密钥生命周期 | 无密钥 401、有效密钥 200、吊销后 401 |
| Web TypeScript 类型检查 | 通过 |
| Web ESLint | 通过 |
| Web 生产构建 | 通过 |
| 浏览器桌面验收 | 1440px，通过 |
| 浏览器移动端验收 | 390px，通过，无页面级横向溢出 |
| 敏感配置检查 | 数据库地址、账号、密码和本地密钥未写入仓库 |

详细验收记录见
[`reports/api-ui-validation.md`](../reports/api-ui-validation.md)。

## 当前架构边界

| 层次 | 主要位置 | 当前职责 |
| --- | --- | --- |
| 数据治理 | `docs/governance/`、`data/` | 来源、授权、质量门禁和生命周期 |
| 交换结构 | `schema/json/` | 可演进的医院交换模型 |
| 数据库 | `schema/postgresql/` | 查询、追溯、审核、审计和服务密钥 |
| 数据流水线 | `src/ohdb_hospital_directory/` | 审计、样例、修复和 seed 生成 |
| API 契约 | `openapi/openapi.yaml` | 服务查询与 Admin 维护边界 |
| API 实现 | `src/ohdb_hospital_directory/api/` | FastAPI、Pydantic 和 Psycopg |
| Web | `apps/web/` | shadcn 维护工作台与 API 使用说明 |

## 已知限制

- 当前有效样例集中在北京，尚不足以验证跨省行政区划和不同类型医院；
- 正式数据 Release、数据版本表和“只读发布库”边界尚未建立；
- 数据再分发授权和代码许可证尚未最终确认，因此当前只提交代码、结构、
  聚合报告和维护模板，不提交 raw、working 或 curated 明细；
- Admin 身份仍是开发阶段的单一环境变量密钥，尚未接入组织身份与角色系统；
- 服务 API 尚未实现限流、配额、缓存、调用统计和密钥轮换；
- 尚未建立 GitHub Actions、自动部署、分支保护和发布流程；
- 公开查询页面尚未从内部维护工作台中独立出来。

## 后续优先级

### P0：建立可公开协作的仓库基线

1. 由项目所有者确认代码、文档和数据许可证；
2. 建立 GitHub Actions，自动运行 Python 测试、OpenAPI 校验和 Web 构建；
3. 增加贡献指南、Issue/PR 模板、行为准则和安全报告入口；
4. 启用分支保护、Dependabot 和 Secret scanning；
5. 明确首个公开数据 Release 的来源白名单和验收标准。

### P1：完成医院目录 MVP 发布边界

1. 建立 `dataset_releases` 及发布快照，只让服务 API 读取已发布数据；
2. 增加行政区划标准映射和代码完整性校验；
3. 扩充北京以外、不同医院类型的官方来源样例；
4. 增加院区、多官网、多来源冲突和医院合并场景；
5. 增加服务 API 限流、配额、缓存和按密钥调用指标；
6. 将 Admin 单一密钥升级为维护者身份和细粒度角色。

### P2：面向公众和社区协作

1. 实现独立的公众医院查询页面；
2. 提供数据更新时间、来源、纠错和贡献入口；
3. 发布首个经过授权审核的数据 Release；
4. 发布数据质量指标和变更记录；
5. 根据部署、安全和维护节奏评估是否拆分 API 与 Web。

## 本地验收命令

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
pnpm --dir apps/web run typecheck
pnpm --dir apps/web run lint
pnpm --dir apps/web run build
```

API 启动需要三个仅服务端可见的环境变量：

- `OHDB_DATABASE_URL`
- `OHDB_ADMIN_API_KEY`
- `OHDB_API_KEY_PEPPER`

变量示例见 [`.env.example`](../.env.example)，真实值不得提交到 Git。
