# API 设计

## 当前判断

医院样本已经完成 JSON Schema、PostgreSQL 导入和真实查询验收，因此现在适合固定 API 契约并实现北京开发切片。首版 FastAPI 服务和 shadcn 维护工作台已经落地，用来验证查询、来源追溯、乐观并发、审计和软删除闭环。

跨地区来源、结构化院区和多来源冲突样本仍未覆盖，因此当前实现属于开发版，不应被视为正式公开发布服务。后续字段演进仍以 JSON Schema 和 OpenAPI 为边界，不因首版页面而提前固化所有扩展字段。

## 接口边界

| 接口面 | 路径 | 使用者 | 规则 |
| --- | --- | --- | --- |
| 服务查询 | `/v1/hospitals` | 查询页面、第三方服务 | Bearer API Key、只读，只读取已发布数据 |
| 服务详情 | `/v1/hospitals/{id}` | 查询页面、第三方服务 | Bearer API Key、只读，包含来源和更新时间 |
| 服务密钥管理 | `/v1/admin/api-keys` | 数据维护后台 | 管理员认证，生成、列出和吊销服务密钥 |
| 内部列表与创建 | `/v1/admin/hospitals` | 数据维护后台 | 必须认证，写入证据和审计日志 |
| 内部读取、更新、删除 | `/v1/admin/hospitals/{id}` | 数据维护后台 | 必须认证，使用乐观并发控制 |

服务 API 与内部维护 API 可以由同一个代码仓库实现，但部署时应允许关闭
Admin 路由或将其限制在内网。公开页面不得直接调用 Admin API。

## CRUD 语义

### Create

- 使用 `POST /v1/admin/hospitals`；
- 客户端提供 `Idempotency-Key`，防止重试创建重复医院；
- 必须提供 `X-Change-Reason`；
- 至少提交标准名称、行政区划和一条字段级来源证据；
- 服务端生成医院 ID、记录版本和更新时间；
- 登记号或其他唯一标识冲突返回 `409`。

### Read

- 服务读取只返回已发布且未软删除的数据；
- 内部读取返回 `recordVersion` 和 `deletedAt`；
- 内部单条响应通过 `ETag` 暴露当前记录版本。

### Update

- 使用 `PATCH`，不使用完整替换的 `PUT`；
- 必须提交最新 `ETag` 对应的 `If-Match`；
- 数组字段采用整体替换语义；
- 每次修改都必须附带变更原因和覆盖修改字段的来源证据；
- 版本不匹配返回 `412`，缺少 `If-Match` 返回 `428`。

### Delete

- `DELETE` 只执行维护层软删除，设置 `deleted_at`；
- 不删除医院、院区、来源记录或来源主张；
- 软删除不代表现实中的医院已经关闭，医院运营状态仍由 `status` 表达；
- 删除同样需要 `If-Match` 和变更原因。

## 并发与审计

`hospitals.record_version` 是递增的维护版本。服务读取时生成类似 `"hospital-42"` 的强 `ETag`，更新时执行条件更新：

```sql
update hospitals
set
  canonical_name = :canonical_name,
  record_version = record_version + 1,
  updated_at = now()
where id = :hospital_id
  and record_version = :expected_version
  and deleted_at is null;
```

影响行数为零时重新读取记录，以区分不存在、已删除和版本冲突。

每次 Admin 写操作向 `hospital_change_events` 追加不可变事件，至少保存操作者、原因、变更字段、前后快照、请求 ID 和幂等键。字段事实仍写入 `source_claims`，审计事件不能替代来源证据。

## 鉴权

鉴权分为两个相互隔离的凭据面：

- Admin API 使用 `X-OHDB-Admin-Key`，只允许在内网开发和早期维护阶段使用；
- 服务查询使用 `Authorization: Bearer <API_KEY>`，当前作用域固定为
  `hospitals:read`；
- 服务密钥的明文只在创建时返回一次，数据库只保存服务端 pepper 与明文组合的
  SHA-256 哈希、非敏感前缀、状态和审计元数据；
- 密钥可以设置过期时间，吊销后立即失效。

管理员密钥和服务端 pepper 只能来自运行环境或密钥管理服务，不得进入仓库。
FastAPI 分别使用 `APIKeyHeader` 和 `HTTPBearer` 安全依赖，使两类鉴权要求进入
生成的 OpenAPI。对外开放 Admin API 前，应替换为组织身份系统和细粒度角色。

浏览器不保存数据库账号。维护页面只把 Admin API Key 放入
`sessionStorage`，关闭标签页后失效。由于 HTTP 请求头只允许安全的字节范围，
中文变更原因由前端进行百分号编码，API 解码后再写入审计事件。

## 错误与可恢复性

错误统一返回 `application/problem+json`，同时提供稳定业务错误码和请求 ID。主要状态码：

| 状态码 | 含义 |
| ---: | --- |
| 400 | 查询参数或请求头无效 |
| 401 | 缺少或无效的管理员身份或服务密钥 |
| 403 | 已认证但无权限 |
| 404 | 记录不存在 |
| 409 | 登记号等业务唯一性冲突 |
| 412 | `If-Match` 版本过期 |
| 422 | 来源证据或领域规则不成立 |
| 428 | 写操作缺少 `If-Match` |

## 已实现的纵向切片

1. 服务列表和详情读取 PostgreSQL，使用 Bearer API Key，并返回开发数据版本响应头；
2. Admin 列表和详情使用独立管理员密钥鉴权；
3. Admin 可以生成、列出和吊销只读服务 API Key；
4. Create 同时写入医院、关系数据、来源证据和审计事件；
5. Patch 使用 `ETag` / `If-Match` 和递增记录版本；
6. Delete 执行维护层软删除；
7. shadcn 维护页覆盖概览、医院 CRUD、API 使用说明和服务密钥管理；
8. 北京 30 条样例已通过 API 和浏览器端到端验收。

下一步是增加跨地区、院区和多来源冲突集成测试，再建立正式
`dataset_releases` 发布读取边界。首版继续使用 FastAPI、Pydantic 和
Psycopg 3，不引入 ORM。
