# OpenHospitalDatabase 多仓库规划

## 品牌与组织短名

- 对外品牌：`OpenHospitalDatabase`
- 简称：`OHDB`
- GitHub Organization URL 短名：`OpenHospitalDatabase`

GitHub 组织地址使用 `https://github.com/OpenHospitalDatabase`。代码包、Schema 标识和 API 响应头统一使用 `ohdb` / `OHDB`，避免品牌与技术标识分裂。

## 建议的仓库

| 仓库 | 阶段 | 职责 |
| --- | --- | --- |
| `.github` | 立即 | 组织首页、贡献规范、行为准则、Issue/PR 模板 |
| `hospital-directory` | 立即 | 全国三甲医院目录、采集清洗、Schema、API 和查询页面 |
| `disease-dataset-schemas` | 当前整理 | 专病数据集字段模型、数据字典、JSON Schema 等 |
| `familycare` | 当前调研 | 家庭成员健康管理、可穿戴设备接入和数据互操作 |
| `clinical-cases` | 谨慎启动 | 经授权且充分脱敏或合成的病例样例和验证数据 |

## 为什么当前不拆分 API 与 Web

医院数据、API 和基础查询页面在 MVP 阶段共享同一数据版本与发布节奏。放在 `hospital-directory` 一个仓库中，可以让一次变更同时完成：

```text
来源与清洗规则
      ↓
数据 Schema 与发布物
      ↓
API 契约
      ↓
查询页面
```

只有出现以下情况之一时，再把 `apps/api` 或 `apps/web` 拆成独立仓库：

- 部署权限或安全边界不同；
- 发布节奏长期独立；
- 维护团队和贡献者明显分离；
- 单仓库 CI、依赖或版本管理已经成为实际负担。

## 组织初始化建议

1. 选择 GitHub Free for organizations。
2. 至少设置两名可信 Owner，避免组织成为单点。
3. Owner 强制启用双因素认证。
4. 默认仓库权限设为 `Read`，写权限通过团队授予。
5. 初期建立 `maintainers`、`data-reviewers` 两个团队。
6. 公开仓库启用 Secret scanning、Dependabot 和分支保护。
7. 原始抓取与未确认授权的数据不上传到公开仓库。

## 仓库命名规则

- 使用小写英文和连字符；
- 名称表达领域职责，不带具体技术栈；
- 不把年份放进仓库名；
- API 版本、数据版本和 Schema 版本在仓库内独立管理。
