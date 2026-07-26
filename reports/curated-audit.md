# Curated hospital data audit

- Status: `pass_with_warnings`
- Source: `2026 全国三甲医院清单-最终清洗版.xlsx`
- SHA-256: `feb619df3bc2615b7e05a5e15e0ec60d217d3bf004aa3e070f1f237bfa7147b0`
- Records: 1598
- Errors: 0
- Warnings: 5

## Quality issues

| Severity | Code | Message |
| --- | --- | --- |
| warning | `low_field_coverage` | Field 登记号 coverage is below the current quality target. |
| warning | `low_field_coverage` | Field 审批机构 coverage is below the current quality target. |
| warning | `low_field_coverage` | Field 区县 coverage is below the current quality target. |
| warning | `low_field_coverage` | Field 详细地址 coverage is below the current quality target. |
| warning | `low_source_evidence_coverage` | Too few rows contain field-level source evidence comments. |

## Field coverage

| Field | Non-empty | Rate | Evidence comments |
| --- | ---: | ---: | ---: |
| 登记号 | 48/1598 | 3.0% | 43 |
| 审批机构 | 44/1598 | 2.8% | 43 |
| 标准名称 | 1598/1598 | 100.0% | 0 |
| 别名或旧称 | 215/1598 | 13.5% | 0 |
| 院区分院信息 | 68/1598 | 4.3% | 0 |
| 省份 | 1598/1598 | 100.0% | 0 |
| 城市 | 1598/1598 | 100.0% | 0 |
| 区县 | 672/1598 | 42.0% | 0 |
| 详细地址 | 43/1598 | 2.7% | 43 |
| 诊疗科目 | 43/1598 | 2.7% | 43 |
| 官网 | 1279/1598 | 80.0% | 0 |

## Source evidence

Rows with at least one field-level source comment: 43/1598 (2.7%).
