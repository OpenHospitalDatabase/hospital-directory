export type HospitalStatus =
  "active" | "merged" | "closed" | "planned" | "unknown"

export type ReviewStatus =
  "pending" | "accepted" | "rejected" | "conflicted" | "stale"

export interface Region {
  provinceCode: string | null
  provinceName: string | null
  cityCode: string | null
  cityName: string | null
  districtCode: string | null
  districtName: string | null
}

export interface Grade {
  level: string | null
  class: string | null
  label: string | null
}

export interface HospitalAlias {
  name: string
  type: "short_name" | "former_name" | "common_name" | "english_name" | "alias"
}

export interface HospitalChannel {
  type:
    | "official_website"
    | "phone"
    | "email"
    | "wechat"
    | "mini_program"
    | "app"
    | "appointment"
    | "internet_hospital"
    | "other"
  label: string | null
  value: string
  official: boolean
  status: "verified" | "suspected" | "inactive" | "unknown"
}

export interface Campus {
  id: string
  name: string
  isMain: boolean
  region: Region
  address: string | null
  location: {
    longitude: number
    latitude: number
    coordinateSystem: "WGS84" | "GCJ02" | "BD09" | "unknown"
  } | null
  status: "active" | "renovating" | "closed" | "planned" | "unknown"
  extensions: Record<string, unknown>
}

export interface SourceEvidence {
  name: string
  url: string
  collectedAt: string | null
  dataAsOf: string | null
  fields: string[]
}

export interface HospitalSummary {
  id: string
  canonicalName: string
  institutionCode: string | null
  registrationNumber: string | null
  countryCode: "CN"
  region: Region
  grade: Grade | null
  status: HospitalStatus
  mainCampusAddress: string | null
  schemaVersion: string
  lastVerifiedAt: string | null
}

export interface Hospital extends HospitalSummary {
  aliases: HospitalAlias[]
  campuses: Campus[]
  channels: HospitalChannel[]
  extensions: Record<string, unknown>
  provenance: {
    reviewStatus: ReviewStatus
    sources: SourceEvidence[]
  }
  updatedAt: string
}

export interface AdminHospitalSummary {
  hospital: HospitalSummary
  recordVersion: number
  deletedAt: string | null
}

export interface AdminHospital {
  hospital: Hospital
  recordVersion: number
  deletedAt: string | null
}

export interface AdminHospitalPage {
  items: AdminHospitalSummary[]
  page: {
    limit: number
    nextCursor: string | null
  }
}

export interface Problem {
  title?: string
  detail?: string
  code?: string
}

export type ServiceApiKeyStatus = "active" | "expired" | "revoked"

export interface ServiceApiKey {
  id: string
  name: string
  keyPrefix: string
  scopes: ["hospitals:read"]
  status: ServiceApiKeyStatus
  expiresAt: string | null
  lastUsedAt: string | null
  createdBy: string
  createdAt: string
  revokedAt: string | null
}

export interface ServiceApiKeyCreated {
  key: ServiceApiKey
  apiKey: string
}

export interface SourceEvidenceWrite {
  name: string
  url: string
  collectedAt: string
  dataAsOf: string | null
  fields: string[]
}

export interface HospitalWrite {
  canonicalName: string
  institutionCode: string | null
  registrationNumber: string | null
  region: Region
  grade: Grade | null
  status: HospitalStatus
  aliases: HospitalAlias[]
  campuses: Campus[]
  channels: HospitalChannel[]
  extensions: Record<string, unknown>
  provenance: {
    reviewStatus: "pending"
    sources: SourceEvidenceWrite[]
  }
}
