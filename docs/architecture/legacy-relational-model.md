# 数据模型与表结构

> 状态：历史设计参考。该版本在需求尚未稳定时拆分了较多业务表，不再作为首版实施基线。当前实施模型以 `schema/postgresql/001_core.sql` 为准；只有进入稳定查询、约束或统计范围的扩展字段，才逐步从 JSONB 提升为正式列或关联表。

## 设计原则

1. **主表只放低频稳定字段。** `hospitals` 只保存识别、行政归属、登记资质、当前状态和当前等级缓存；简介、Logo、官网、公众号、科室、优势学科、自研药物、指标等信息全部拆表。
2. **医院主体稳定，院区独立变化。** 三甲医院经常存在多个院区，地址、电话、门诊服务和官网子页面都应归属院区。
3. **当前字段可缓存，历史事实进历史表。** 例如当前等级放在 `hospitals` 便于查询，完整等级变更放在 `hospital_grade_history`。
4. **来源证据独立保存。** 原始快照、解析记录、字段主张和人工审核记录要能追溯。
5. **列表 API 扁平，详情 API 聚合。** 数据库保持规范化，发布层通过视图或服务层组装。
6. **指标字段保留口径。** 床位数、门诊量、医护人员数必须带年份、来源和可信度。

## ER 关系草图

```mermaid
erDiagram
  hospitals ||--o{ campuses : has
  hospitals ||--o{ hospital_profiles : describes
  hospitals ||--o{ hospital_aliases : has
  hospitals ||--o{ hospital_grade_history : has
  hospitals ||--o{ hospital_external_ids : maps
  hospitals ||--o{ hospital_metrics : measures
  hospitals ||--o{ hospital_relationships : relates
  hospitals ||--o{ hospital_rankings : ranks
  hospitals ||--o{ hospital_media_assets : owns
  hospitals ||--o{ hospital_departments : offers
  hospital_departments ||--o{ hospital_department_profiles : describes
  hospital_departments ||--o{ hospital_department_registration_mappings : maps
  hospitals ||--o{ hospital_strengths : features
  hospitals ||--o{ hospital_clinical_expertise : specializes
  hospitals ||--o{ hospital_clinical_statistics : summarizes
  hospitals ||--o{ hospital_service_notes : informs
  hospitals ||--o{ hospital_drugs : researches
  hospitals ||--o{ insurance_designations : accepts
  hospitals ||--o{ web_presences : publishes
  campuses ||--o{ campus_contacts : has
  campuses ||--o{ web_presences : publishes
  campuses ||--o{ insurance_designations : accepts
  data_sources ||--o{ source_snapshots : captures
  source_snapshots ||--o{ source_records : contains
  source_records ||--o{ source_claims : extracts
```

## 核心表

### `hospitals` 医院主体表

| 字段 | 类型建议 | 说明 |
| --- | --- | --- |
| `id` | UUID | 内部稳定 ID |
| `canonical_name` | text | 标准医院名称 |
| `display_name` | text | 前端展示名，来源于本体 `show_name` 或人工维护 |
| `short_name` | text | 常用简称 |
| `english_name` | text | 英文名 |
| `hospital_kind` | text | 综合医院、专科医院、中医医院等 |
| `ownership_type` | text | 公立、民营、军队等 |
| `operation_nature` | text | 非营利、营利等 |
| `grade_level` | text | 三级、二级等 |
| `grade_class` | text | 甲等、乙等、未定等 |
| `grade_label` | text | 三级甲等 |
| `registration_no` | text | 医疗机构登记号 |
| `license_no` | text | 医疗机构执业许可证号 |
| `unified_social_credit_code` | text | 统一社会信用代码 |
| `legal_representative` | text | 法定代表人 |
| `principal` | text | 主要负责人 |
| `established_year` | integer | 建院年份 |
| `province_code` | text | 省级行政区划代码 |
| `city_code` | text | 市级行政区划代码 |
| `district_code` | text | 区县行政区划代码 |
| `status` | text | active、merged、closed、unknown |
| `last_verified_at` | timestamptz | 最后人工或自动核验时间 |

### `hospital_profiles` 医院简介表

| 字段 | 类型建议 | 说明 |
| --- | --- | --- |
| `id` | bigserial | 主键 |
| `hospital_id` | UUID | 医院 |
| `profile_type` | text | overview、history、culture、research、honor |
| `title` | text | 标题 |
| `content` | text | 简介正文 |
| `source_id` | bigint | 来源 |
| `review_status` | text | pending、accepted、rejected、stale |
| `last_verified_at` | timestamptz | 最后核验时间 |

### `campuses` 院区表

| 字段 | 类型建议 | 说明 |
| --- | --- | --- |
| `id` | UUID | 院区 ID |
| `hospital_id` | UUID | 所属医院 |
| `name` | text | 院区名称 |
| `campus_type` | text | 总院、分院、门诊部、互联网医院等 |
| `is_main` | boolean | 是否主院区 |
| `province_code` / `city_code` / `district_code` | text | 院区所在地 |
| `address` | text | 标准地址 |
| `address_detail` | text | 楼栋、门诊部、入口等细节 |
| `longitude` / `latitude` | numeric | WGS84 或统一坐标系 |
| `coordinate_system` | text | 坐标系，如 WGS84、GCJ02、BD09、unknown |
| `raw_coordinate_text` | text | 原始坐标文本，兼容本体“纬度，经度”格式 |
| `geo_source` | text | 高德、百度、腾讯、人工、官网 |
| `transport_note` | text | 来院路线 |
| `status` | text | active、renovating、closed、unknown |
| `last_verified_at` | timestamptz | 最后核验时间 |

### `web_presences` 官网与线上渠道表

| 字段 | 类型建议 | 说明 |
| --- | --- | --- |
| `id` | bigserial | 主键 |
| `hospital_id` | UUID | 医院 |
| `campus_id` | UUID | 可选，院区官网或院区页面 |
| `platform` | text | official_site、wechat、mini_program、app、appointment、internet_hospital |
| `title` | text | 页面或渠道名称 |
| `url` | text | 链接 |
| `account_id` | text | 公众号原始 ID、服务号 ID、小程序 AppID 等 |
| `qr_asset_id` | bigint | 公众号或小程序二维码媒体资产 |
| `is_official` | boolean | 是否官方 |
| `verified_status` | text | verified、suspected、inactive |
| `source_id` | bigint | 来源 |
| `last_verified_at` | timestamptz | 最后核验时间 |

### `hospital_media_assets` 媒体资产表

| 字段 | 类型建议 | 说明 |
| --- | --- | --- |
| `id` | bigserial | 主键 |
| `hospital_id` | UUID | 医院 |
| `campus_id` | UUID | 可选，院区图片 |
| `asset_type` | text | logo、emblem、building、campus_photo、wechat_qr、doctor_photo |
| `title` | text | 资产名称 |
| `storage_provider` | text | s3、oss、cos、r2、local |
| `bucket_name` | text | 存储桶 |
| `object_key` | text | 对象键 |
| `storage_path` | text | 内部存储路径 |
| `public_url` | text | 对外访问 URL |
| `source_url` | text | 原始来源 URL |
| `mime_type` | text | 文件类型 |
| `file_size_bytes` | bigint | 文件大小 |
| `sha256` | text | 文件哈希 |
| `copyright_note` | text | 版权说明 |
| `review_status` | text | pending、accepted、rejected、stale |

### `campus_contacts` 联系方式表

| 字段 | 类型建议 | 说明 |
| --- | --- | --- |
| `id` | bigserial | 主键 |
| `hospital_id` | UUID | 医院 |
| `campus_id` | UUID | 可选，归属院区 |
| `contact_type` | text | 总机、咨询、预约、急诊、投诉、传真、邮箱 |
| `label` | text | 对外展示名称 |
| `value` | text | 电话、邮箱或其他联系值 |
| `extension` | text | 分机号 |
| `is_public` | boolean | 是否公开展示 |
| `source_id` | bigint | 来源 |
| `last_verified_at` | timestamptz | 最后核验时间 |

### `hospital_grade_history` 等级历史表

| 字段 | 类型建议 | 说明 |
| --- | --- | --- |
| `id` | bigserial | 主键 |
| `hospital_id` | UUID | 医院 |
| `grade_level` | text | 三级 |
| `grade_class` | text | 甲等 |
| `grade_label` | text | 三级甲等 |
| `authority` | text | 评审或公告机关 |
| `announced_on` | date | 公告日期 |
| `effective_from` / `effective_to` | date | 有效期 |
| `evidence_url` | text | 证据链接 |
| `review_status` | text | pending、accepted、rejected |

### `hospital_metrics` 医院指标表

| 字段 | 类型建议 | 说明 |
| --- | --- | --- |
| `id` | bigserial | 主键 |
| `hospital_id` | UUID | 医院 |
| `campus_id` | UUID | 可选，指标能归属院区时填写 |
| `metric_year` | integer | 统计年份 |
| `beds_total` | integer | 编制床位 |
| `beds_open` | integer | 开放床位 |
| `outpatient_visits_annual` | bigint | 年门诊量 |
| `daily_outpatient_visits` | integer | 日均门诊量 |
| `staff_total` | integer | 职工总数 |
| `doctors_total` | integer | 医师数 |
| `nurses_total` | integer | 护士数 |
| `source_id` | bigint | 来源 |
| `confidence_level` | smallint | 1-5 可信度 |

### `hospital_relationships` 医院关系表

| 字段 | 类型建议 | 说明 |
| --- | --- | --- |
| `id` | bigserial | 主键 |
| `hospital_id` | UUID | 医院 |
| `relationship_type` | text | medical_partnership、supervising_authority、parent、branch、medical_group、managed_by、affiliated_university、other |
| `related_hospital_id` | UUID | 可选，关联库内医院 |
| `related_name` | text | 关联机构名称，未入库时保留文本 |
| `relationship_label` | text | 原始关系说明 |
| `valid_from` / `valid_to` | date | 关系有效期 |
| `source_id` | bigint | 来源 |
| `evidence_url` | text | 证据链接 |
| `review_status` | text | pending、accepted、rejected、stale |

用于承载本体字段 `belong_to_medical_partnerships`、`higher_authority`、`attribution`，也可记录医联体、医共体、医院集团、托管关系和上级主管机构。

### `hospital_rankings` 医院排名表

| 字段 | 类型建议 | 说明 |
| --- | --- | --- |
| `id` | bigserial | 主键 |
| `hospital_id` | UUID | 医院 |
| `department_id` | bigint | 可选，专科排名关联标准科室 |
| `ranking_name` | text | 榜单名称 |
| `ranking_year` | integer | 榜单年份 |
| `specialty_field` | text | 领域或专科 |
| `rank_no` | integer | 排名 |
| `ranking_scope` | text | national、province、city、specialty、unknown |
| `source_id` | bigint | 来源 |
| `evidence_url` | text | 证据链接 |
| `review_status` | text | pending、accepted、rejected、stale |

用于承载本体 `rank` 子结构，例如“榜单名称、年份、领域、排名”。

### `hospital_strengths` 优势学科表

| 字段 | 类型建议 | 说明 |
| --- | --- | --- |
| `id` | bigserial | 主键 |
| `hospital_id` | UUID | 医院 |
| `campus_id` | UUID | 可选，归属院区 |
| `department_id` | bigint | 可选，关联标准科室 |
| `strength_type` | text | advantage_discipline、key_specialty、medical_center、lab、research_platform |
| `name` | text | 优势学科或称号名称 |
| `level` | text | national、province、city、hospital |
| `authority` | text | 授予或认定机关 |
| `announced_on` | date | 公告日期 |
| `evidence_url` | text | 证据链接 |
| `review_status` | text | pending、accepted、rejected、stale |

### `hospital_department_profiles` 科室画像表

| 字段 | 类型建议 | 说明 |
| --- | --- | --- |
| `id` | bigserial | 主键 |
| `hospital_department_id` | bigint | 医院科室 |
| `description` | text | 科室简介 |
| `description_source_text` | text | 科室简介来源名称 |
| `expertise_text` | text | 专长领域原文 |
| `expertise_source_text` | text | 专长领域来源名称 |
| `source_id` | bigint | 来源 |
| `review_status` | text | pending、accepted、rejected、stale |

用于承载本体科室子结构中的 `description`、`description_doc_name`、`field_of_expertise`、`field_of_expertise_doc_name`。

### `hospital_department_registration_mappings` 科室挂号映射表

| 字段 | 类型建议 | 说明 |
| --- | --- | --- |
| `id` | bigserial | 主键 |
| `hospital_department_id` | bigint | 医院科室 |
| `registration_department_name` | text | 对应挂号科室名称 |
| `superior_name` | text | 上级挂号科室名称 |
| `source_text` | text | 映射来源说明 |
| `source_id` | bigint | 来源 |
| `review_status` | text | pending、accepted、rejected、stale |

用于承载本体 `registration_dept` 子结构，解决医院官网科室名和挂号系统科室名不一致的问题。

### `hospital_clinical_expertise` 医院临床擅长表

| 字段 | 类型建议 | 说明 |
| --- | --- | --- |
| `id` | bigserial | 主键 |
| `hospital_id` | UUID | 医院 |
| `campus_id` | UUID | 可选，院区 |
| `department_id` | bigint | 可选，标准科室 |
| `expertise_type` | text | disease、disease_category、symptom、surgery、surgery_category、non_surgical_treatment、non_surgical_treatment_category |
| `name` | text | 擅长对象名称 |
| `ontology_ref_type` | text | 关联本体类型 |
| `ontology_ref_key` | text | 关联本体 ID 或标准码 |
| `source_id` | bigint | 来源 |
| `confidence_level` | smallint | 1-5 可信度 |
| `review_status` | text | pending、accepted、rejected、stale |

用于承载本体 `be_good_at_*` 系列字段，支持按疾病、症状、手术和治疗方式检索医院。

### `hospital_service_notes` 医院服务说明表

| 字段 | 类型建议 | 说明 |
| --- | --- | --- |
| `id` | bigserial | 主键 |
| `hospital_id` | UUID | 医院 |
| `campus_id` | UUID | 可选，院区 |
| `department_id` | bigint | 可选，标准科室 |
| `note_type` | text | appointment、registration、outpatient、traffic、notice、other |
| `title` | text | 标题 |
| `content` | text | 说明正文 |
| `source_id` | bigint | 来源 |
| `review_status` | text | pending、accepted、rejected、stale |

用于承载本体 `appointment_notes`，也可扩展门诊须知、停诊公告和交通提示。

### `hospital_clinical_statistics` 医院临床统计画像表

| 字段 | 类型建议 | 说明 |
| --- | --- | --- |
| `id` | bigserial | 主键 |
| `hospital_id` | UUID | 医院 |
| `department_id` | bigint | 可选，标准科室 |
| `stat_type` | text | disease、operation、treatment、inhospital_treatment_outcome |
| `stat_basis` | text | 统计口径，例如就诊第一诊断、手术记录名称 |
| `total_count` | bigint | 总数量 |
| `first_level_name` | text | 一级名称 |
| `second_level_name` | text | 二级名称 |
| `item_count` | bigint | 分项数量 |
| `probability` | numeric | 分项概率 |
| `source_id` | bigint | 来源 |
| `review_status` | text | pending、accepted、rejected、stale |

用于承载本体中的疾病统计、手术统计、非手术治疗统计和住院治疗效果统计。该表属于画像扩展，发布时应标明统计口径和来源。

### `hospital_drugs` 自研药物与院内制剂表

| 字段 | 类型建议 | 说明 |
| --- | --- | --- |
| `id` | bigserial | 主键 |
| `hospital_id` | UUID | 医院 |
| `department_id` | bigint | 可选，研发或牵头科室 |
| `drug_name` | text | 药物或制剂名称 |
| `drug_type` | text | self_developed_drug、hospital_preparation、innovative_drug_project |
| `approval_no` | text | 批准文号或备案号 |
| `indication` | text | 适应症 |
| `project_stage` | text | research、clinical、approved、marketed、unknown |
| `evidence_url` | text | 证据链接 |
| `review_status` | text | pending、accepted、rejected、stale |

## 扩展表

- `hospital_aliases`：简称、别名、历史名称、英文名、曾用名。
- `hospital_profiles`：医院简介、历史沿革、科研介绍、荣誉介绍等长文本。
- `hospital_external_ids`：丁香园 ID、摩熵 ID、地图 POI ID、医保机构编码、公开登记号等。
- `hospital_media_assets`：Logo、院徽、院区图、公众号二维码等媒体文件，只保存对象存储路径和元数据。
- `department_dictionary`：标准科室字典。
- `hospital_departments`：医院或院区的科室清单、重点专科标识。
- `hospital_department_profiles`：科室简介、专长领域和来源说明。
- `hospital_department_registration_mappings`：医院科室与挂号科室之间的映射。
- `hospital_relationships`：医联体、医共体、医院集团、上级主管机构、父级机构、托管关系。
- `hospital_rankings`：医院榜单、专科领域、年份和排名。
- `hospital_strengths`：优势学科、重点专科、国家医学中心、区域医疗中心、重点实验室、研究平台。
- `hospital_clinical_expertise`：擅长疾病、症状、手术和非手术治疗。
- `hospital_service_notes`：预约挂号须知、门诊服务说明、交通和公告类长文本。
- `hospital_clinical_statistics`：诊断、手术、治疗和住院治疗效果等统计画像。
- `hospital_drugs`：自研药物、院内制剂、创新药项目。
- `insurance_designations`：医保定点机构编码、医保区划、定点状态。
- `data_sources`、`source_snapshots`、`source_records`、`source_claims`：来源和字段级证据，`source_claims.entity_key` 使用文本保存目标主键，兼容 UUID 和自增 ID。
- `change_events`：字段变更日志和人工审核记录。

## 常见联查

### 医院详情

从 `hospitals` 出发，左连接：

- `campuses`：院区列表。
- `campus_contacts`：电话和邮箱。
- `web_presences`：官网、公众号、预约入口。
- `hospital_media_assets`：Logo、院徽、二维码、院区图片。
- `hospital_grade_history`：当前等级来源和历史。
- `insurance_designations`：医保定点信息。
- `hospital_departments`：科室清单。
- `hospital_department_profiles`：科室简介和专长领域。
- `hospital_department_registration_mappings`：挂号科室映射。
- `hospital_strengths`：优势学科和重点专科。
- `hospital_clinical_expertise`：擅长疾病、症状、手术和治疗。
- `hospital_rankings`：医院或专科排名。
- `hospital_relationships`：医联体、主管机构和医院集团关系。
- `hospital_service_notes`：预约挂号和门诊服务说明。
- `hospital_drugs`：自研药物和院内制剂。
- `hospital_metrics`：最新年度床位和人员指标。

### 附近院区

以 `campuses` 作为主表，通过坐标做空间查询，再连接 `hospitals` 过滤 `grade_label='三级甲等'` 和 `status='active'`。

### 名称归一

查询 `hospitals.canonical_name` 和 `hospital_aliases.alias`，结合行政区划、外部 ID、地址相似度做匹配。

### 数据核验后台

查询 `source_claims` 中同一字段的多来源值，按来源优先级、采集时间、人工审核状态生成待处理任务。
