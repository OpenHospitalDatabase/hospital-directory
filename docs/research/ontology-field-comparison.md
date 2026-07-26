# 医疗机构本体字段对照

采集时间：2026-07-07

来源：当前 Chrome 中的模型管理页 `http://192.168.8.20:8880/home.html`，知识模型/知识库模型 `V2.0-20260622`，字段设计表中的 `医疗机构本体 hospital_onto`。详情页只作为样例数据展示，不作为字段完整性依据。

## 字段分组

| 本体字段 | 英文字段 | 数据类型 | 重复 | 推荐落表 | 处理建议 |
| --- | --- | --- | --- | --- | --- |
| 标准名称 | `standard_name` | massenum |  | `hospitals.canonical_name` | 已覆盖。 |
| 展示名称 | `show_name` | massenum |  | `hospitals.display_name` | 新增展示名缓存，用于前端显示。 |
| 同义词 | `alias` | 医疗机构本体 | Y | `hospital_aliases` | 已覆盖。 |
| 父亲 | `attribution` | 医疗机构本体 | Y | `hospital_relationships` | 新增机构关系，表示上级、父级或归属关系。 |
| 类别 | `category` | 医疗机构类别本体 | Y | `hospitals.hospital_kind` + `hospital_relationships`/字典 | 主类别缓存到主体表，多类别可通过来源主张或后续字典扩展。 |
| 医院介绍 | `description` | text |  | `hospital_profiles` | 已覆盖。 |
| 医院介绍来源 | `description_doc_name` | text |  | `source_records` / `source_claims` | 作为字段来源，不单独落业务字段。 |
| 所属医联体 | `belong_to_medical_partnerships` | massenum |  | `hospital_relationships` | 新增，关系类型 `medical_partnership`。 |
| 上级主管机构 | `higher_authority` | text |  | `hospital_relationships` | 新增，关系类型 `supervising_authority`。 |
| 医院等级 | `hospital_level` | massenum |  | `hospital_grade_history` + `hospitals.grade_*` | 已覆盖。 |
| 医院性质 | `hospital_nature` | massenum |  | `hospitals.ownership_type` / `operation_nature` | 已覆盖。 |
| 总床位数 | `total_bed_number` | num |  | `hospital_metrics.beds_total` / `beds_open` | 已覆盖，需保留年份和来源。 |
| 医院电话 | `hospital_telephone` | text |  | `campus_contacts` | 已覆盖，多号码应拆多行。 |
| 医院地址 | `hospital_address` | 医疗机构本体\|医院地址类 |  | `campuses` | 已覆盖，补充坐标系和原始坐标文本。 |
| 所在省/城市/区县 | `province` / `city` / `district` | massenum/text |  | `campuses` + `admin_regions` | 已覆盖。 |
| 经纬度 | `longitude_and_latitude` | position |  | `campuses.longitude` / `latitude` | 补充 `coordinate_system`、`raw_coordinate_text`。 |
| 地址 | `address` | text |  | `campuses.address` | 已覆盖。 |
| 地址来源 | `other_definition_doc_name` | text |  | `source_records` / `source_claims` | 作为字段来源。 |
| 乘车路线 | `route` | text |  | `campuses.transport_note` | 已覆盖。 |
| 医保定点类型 | `medical_insurance_type` | enum | Y | `insurance_designations.insurance_type` | 已覆盖。 |
| 排名 | `rank` | 医疗机构本体\|排名类 | Y | `hospital_rankings` | 新增排名表，记录榜单、年份、领域、名次。 |
| 医院图片 | `pic` | text |  | `hospital_media_assets` | 已覆盖，资产类型可用 `building`、`campus_photo`、`other`。 |
| 科室 | `departments` | 医疗机构本体\|科室类 | Y | `hospital_departments` + 扩展表 | 需要扩展科室简介、专长、挂号科室映射。 |
| 对应挂号科室 | `registration_dept` | 医疗机构本体\|科室\|对应挂号科室类 | Y | `hospital_department_registration_mappings` | 新增，保存医院科室到挂号科室的映射。 |
| 科室简介/来源 | `description` / `description_doc_name` | text |  | `hospital_department_profiles` | 新增科室画像。 |
| 专长领域/来源 | `field_of_expertise` / `field_of_expertise_doc_name` | massenum/text | Y | `hospital_department_profiles.expertise_text` | 新增。 |
| 重点科室类别 | `key_dept_category` | enum | Y | `hospital_strengths` | 已覆盖，可与 `hospital_departments.is_key_specialty` 配合。 |
| 医生 | `doctor` | 医生本体 | Y | 暂不进入医院基础库核心表 | 医生画像属于独立人员域，先保留来源主张。 |
| 对应标准科室 | `std_depts` | 科室本体 | Y | `hospital_departments.department_id` | 已覆盖。 |
| 重点科室 | `key_depts` | 医疗机构本体\|重点科室类 | Y | `hospital_strengths` | 已覆盖，补充来源后可入库。 |
| 预约挂号须知 | `appointment_notes` | text |  | `hospital_service_notes` | 新增服务说明表。 |
| 擅长疾病/类别 | `be_good_at_diseases` / `be_good_at_disease_category` | 疾病本体/疾病类别本体 | Y | `hospital_clinical_expertise` | 新增临床擅长表。 |
| 擅长症状 | `be_good_at_symptom` | 症状本体 | Y | `hospital_clinical_expertise` | 新增。 |
| 擅长手术/类别 | `be_good_at_surgery` / `be_good_at_surgery_category` | 手术本体/手术类别本体 | Y | `hospital_clinical_expertise` | 新增。 |
| 擅长非手术治疗/类别 | `be_good_at_operation` / `be_good_at_operation_category` | 临床非手术治疗本体/类别本体 | Y | `hospital_clinical_expertise` | 新增。 |
| 疾病统计、手术统计、非手术治疗统计、住院治疗效果统计 | `*_stat` | 统计类 |  | `hospital_clinical_statistics` | 新增可选扩展表，记录统计口径、总量、分层项和概率。 |
| 是否删除实体 | `isdeleted` | boolean |  | `hospitals.status` 或 `source_claims` | 映射为状态或来源级删除标记。 |
| 当前本体、实体名称 | `current_belong_onto_name` / `name` | massenum |  | `source_records.entity_hint` / `raw_name` | 作为原始记录元数据。 |

## 新增表优先级

1. `hospital_relationships`：覆盖所属医联体、上级主管机构、父级机构、医院集团和托管关系。
2. `hospital_rankings`：覆盖榜单名称、年份、领域和名次，适合详情页和医院画像。
3. `hospital_clinical_expertise`：覆盖擅长疾病、症状、手术和治疗方式，适合推荐和检索。
4. `hospital_department_profiles`、`hospital_department_registration_mappings`：增强科室画像和挂号科室映射。
5. `hospital_service_notes`：承载预约挂号须知、停诊说明、就诊须知等长文本服务说明。
6. `hospital_clinical_statistics`：承载诊断、手术、治疗、住院治疗效果等统计画像，作为后续扩展。
