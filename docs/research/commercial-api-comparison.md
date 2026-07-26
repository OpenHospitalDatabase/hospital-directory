# 商用 API 结构对照

## 丁香园医疗数据开放平台

来源：`https://open.dxy.cn/doc/3101.html`

### 样例结构特点

丁香园“地区查询医院”接口按省份、市、页码查询医院列表。返回字段偏向登记基础信息：

- 医院名称：`hospitalName`
- 医院类型：`hospitalType`
- 医院等级：`hospitalLevel`
- 省份：`province`
- 地址：`hospitalLocation`
- 医疗机构登记号：`medicalNo`
- 法定代表人：`legalRepresentative`
- 主要负责人：`principal`

### 值得借鉴

- 接口结构清晰，适合按行政区分页同步。
- 医疗机构登记号、法定代表人、主要负责人属于登记层字段，适合放在医院主体表。
- 字段命名稳定，适合 API 发布层做扁平列表。

### 结构缺口

- `hospitalLocation` 会把多个院区地址放进一个字符串，适合拆成院区表。
- 等级字段可能只有“三级医院”，需要单独维护“甲等/乙等”等次。
- 缺少官网、电话、经纬度、城市/区县编码、医保编码、科室、更新时间。
- 缺少字段级来源和最后核验时间。

## 摩熵数科全国医院大全

来源：`https://open.bcpmdata.com/api/143.html`

### 样例结构特点

摩熵数科接口提供医院查询和详情数据，字段覆盖面更宽：

- 医院名称、别名、医院性质、医院类型、医院等级。
- 所在城市、地址、电话、官网。
- 建院年份、床位数、门诊量、医护人数。
- 科室、设备、医保编码、来院路线、医院简介。

### 值得借鉴

- 信息维度接近“医院画像”，适合参考为扩展字段池。
- 包含别名、官网、电话、床位、门诊量、医保编码等产品常用字段。
- 有详情接口思路：列表返回轻量字段，详情返回完整画像。

### 结构缺口

- 多个院区、科室、设备可能以分号字符串表达，关系型查询需要拆表。
- 指标类字段缺少年份、统计口径、来源和可信度。
- 医保编码需要区分医保区划、机构编码、医保定点状态和适用院区。
- 官网字段需要区分主官网、院区页、互联网医院、预约挂号入口。
- 缺少登记号、法人、主要负责人等登记层字段。

## 对我们表结构的启发

| 商用字段 | 推荐落表 | 设计说明 |
| --- | --- | --- |
| 医院名称 | `hospitals.canonical_name` | 标准名称，另建别名表保存简称、历史名、英文名 |
| 医院别名 | `hospital_aliases` | 一条别名一行，支持类型、来源、有效期 |
| 医院等级 | `hospital_grade_history` + `hospitals.grade_*` | 历史表保留证据，主体表缓存当前等级 |
| 医院类型/性质 | `hospitals.hospital_kind`、`ownership_type`、`operation_nature` | 使用字典表或受控枚举 |
| 医疗机构登记号 | `hospitals.registration_no` | 也可同步放入 `hospital_external_ids` |
| 地址 | `campuses.address` | 多地址拆成多个院区 |
| 电话 | `campus_contacts` | 按总机、咨询、预约、急诊等分类 |
| 官网 | `web_presences` | 支持官网、公众号、小程序、App、预约入口 |
| 医保编码 | `insurance_designations` | 与医院或院区关联 |
| 科室 | `hospital_departments` | 关联标准科室字典 |
| 设备 | `hospital_strengths` 或扩展资源表 | 第一阶段先保留为扩展画像，避免污染核心表 |
| 床位/门诊量/医护数 | `hospital_metrics` | 必须记录统计年份和来源 |
| 来院路线 | `campuses.transport_note` | 归属院区 |

## 发布 API 结构建议

列表接口保持扁平，详情接口返回嵌套结构：

```json
{
  "id": "hospital_uuid",
  "name": "北京协和医院",
  "grade": {
    "level": "三级",
    "class": "甲等",
    "label": "三级甲等"
  },
  "type": "综合医院",
  "region": {
    "province": "北京市",
    "city": "北京市",
    "district": "东城区",
    "adcode": "110101"
  },
  "officialWebsite": "https://www.pumch.cn/",
  "campuses": [
    {
      "id": "campus_uuid",
      "name": "东单院区",
      "isMain": true,
      "address": "北京市东城区帅府园1号",
      "location": {
        "longitude": 116.417,
        "latitude": 39.912
      },
      "contacts": [
        {
          "type": "总机",
          "value": "010-69156114"
        }
      ]
    }
  ],
  "sources": [
    {
      "name": "医院官网",
      "url": "https://www.pumch.cn/",
      "verifiedAt": "2026-07-06"
    }
  ]
}
```
