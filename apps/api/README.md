# API application

本目录用于实现服务只读 API 和内部维护 API。`v0.3` 契约见 `../../openapi/openapi.yaml`，设计决策见 `../../docs/architecture/api-design.md`。

首版实现位于 `../../src/ohdb_hospital_directory/api/`，应用目录保留本说明，
避免同时建立第二套 Python 包结构。

当前实现栈：

- FastAPI：路由、请求校验、安全依赖和 OpenAPI 集成；
- Pydantic：请求与响应模型；
- Psycopg 3：直接使用已验证的 PostgreSQL 模型；
- 不在首版引入 ORM，避免同时维护数据库、JSON Schema、OpenAPI 和 ORM 四套字段定义。

服务 API 当前提供：

- `/v1/hospitals` 列表与筛选；
- `/v1/hospitals/{id}` 详情；
- `Authorization: Bearer <API_KEY>` 鉴权；
- 名称和别名关键词搜索；
- 数据版本与 Schema 版本响应头；
- 游标分页和统一错误结构；
- API 只读取已发布数据，不直接读取 raw 或 working 文件。

内部 Admin API 当前提供：

- 独立管理员密钥安全依赖；
- 服务 API Key 生成、元数据列表和吊销；
- 创建医院时同时写入来源记录、来源主张和审计事件；
- `ETag` / `If-Match` 乐观并发；
- 软删除，不物理删除来源和医院记录；
- `Idempotency-Key` 防止创建请求重试产生重复数据；
- 统一的 `application/problem+json` 错误响应。

## 启动

从仓库根目录安装并配置仅服务端可见的环境变量：

```powershell
python -m pip install -e ".[dev]"
$env:OHDB_DATABASE_URL = "<server-side PostgreSQL URL>"
$env:OHDB_ADMIN_API_KEY = "<local development key>"
$env:OHDB_API_KEY_PEPPER = "<server-side service key pepper>"
ohdb-api
```

服务默认监听 `127.0.0.1:8000`。数据库 URL 绝不能通过 `VITE_*` 变量进入
浏览器；管理密钥由维护页面写入当前标签页的 `sessionStorage`。服务 API Key
明文仅在创建响应中返回一次，数据库只保存带服务端 pepper 的 SHA-256 哈希。

当前北京开发切片暂以 `development-beijing-sample` 作为公共响应数据版本。
这只是接口联调能力，不代表样例已通过再分发授权或正式发布审核。
