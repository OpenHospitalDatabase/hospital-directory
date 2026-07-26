# OHDB Hospital Directory Web

基于 Vite、React、TypeScript、Tailwind CSS 和 shadcn/ui 的医院字典维护工作台。

首版支持：

- 北京样例数据概览；
- 医院关键词、区县和状态筛选；
- 医院详情、别名、渠道、来源证据和扩展字段查看；
- 带来源证据的新增和编辑；
- 带变更原因、乐观并发控制和审计记录的软删除。
- 查询与筛选 API 的调用说明、请求和响应示例；
- 服务 API Key 的生成、一次性明文展示、状态查看和吊销。

前端只访问 `/v1/admin/*` HTTP API，不直接连接 PostgreSQL。管理员密钥只保存在
`sessionStorage`，关闭浏览器标签页后失效。

## 本地启动

先从仓库根目录启动 API，再启动 Web：

```powershell
$env:OHDB_DATABASE_URL = "<server-side PostgreSQL URL>"
$env:OHDB_ADMIN_API_KEY = "<local development key>"
$env:OHDB_API_KEY_PEPPER = "<server-side service key pepper>"
.\.venv\Scripts\ohdb-api.exe
```

```powershell
cd apps\web
pnpm install
pnpm dev
```

打开 Vite 输出的本地地址，在“连接 API”对话框中输入同一个开发密钥。
随后可在“API 服务”中生成只读服务密钥。服务密钥与管理员密钥用途不同，
调用查询接口时通过 `Authorization: Bearer <API_KEY>` 发送。
