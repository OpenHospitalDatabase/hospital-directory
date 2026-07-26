from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class ApiModel(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


HospitalStatus = Literal["active", "merged", "closed", "planned", "unknown"]
ReviewStatus = Literal["pending", "accepted", "rejected", "conflicted", "stale"]


class Region(ApiModel):
    provinceCode: str | None = None
    provinceName: str | None = None
    cityCode: str | None = None
    cityName: str | None = None
    districtCode: str | None = None
    districtName: str | None = None


class Grade(ApiModel):
    level: str | None = None
    class_: str | None = Field(default=None, alias="class")
    label: str | None = None


class HospitalAlias(ApiModel):
    name: str = Field(min_length=1)
    type: Literal[
        "short_name", "former_name", "common_name", "english_name", "alias"
    ] = "alias"


class CampusWrite(ApiModel):
    id: str | None = None
    name: str = Field(min_length=1)
    isMain: bool = False
    region: Region | None = None
    address: str | None = None
    location: dict[str, Any] | None = None
    status: Literal["active", "renovating", "closed", "planned", "unknown"] = (
        "unknown"
    )
    extensions: dict[str, Any] = Field(default_factory=dict)


class Channel(ApiModel):
    type: Literal[
        "official_website",
        "phone",
        "email",
        "wechat",
        "mini_program",
        "app",
        "appointment",
        "internet_hospital",
        "other",
    ]
    label: str | None = None
    value: str = Field(min_length=1)
    official: bool = False
    status: Literal["verified", "suspected", "inactive", "unknown"] = "unknown"


class SourceEvidenceWrite(ApiModel):
    name: str = Field(min_length=1)
    url: HttpUrl
    collectedAt: datetime
    dataAsOf: date | None = None
    fields: list[str] = Field(min_length=1)


class MutationProvenance(ApiModel):
    reviewStatus: Literal["pending"] = "pending"
    sources: list[SourceEvidenceWrite] = Field(min_length=1)


class HospitalCreate(ApiModel):
    canonicalName: str = Field(min_length=1, max_length=200)
    institutionCode: str | None = None
    registrationNumber: str | None = None
    region: Region
    grade: Grade | None = None
    status: HospitalStatus = "unknown"
    aliases: list[HospitalAlias] = Field(default_factory=list)
    campuses: list[CampusWrite] = Field(default_factory=list)
    channels: list[Channel] = Field(default_factory=list)
    extensions: dict[str, Any] = Field(default_factory=dict)
    provenance: MutationProvenance


class HospitalPatch(ApiModel):
    canonicalName: str | None = Field(default=None, min_length=1, max_length=200)
    institutionCode: str | None = None
    registrationNumber: str | None = None
    region: Region | None = None
    grade: Grade | None = None
    status: HospitalStatus | None = None
    aliases: list[HospitalAlias] | None = None
    campuses: list[CampusWrite] | None = None
    channels: list[Channel] | None = None
    extensions: dict[str, Any] | None = None
    provenance: MutationProvenance


class DeleteRequest(ApiModel):
    provenance: MutationProvenance


class ServiceApiKeyCreate(ApiModel):
    name: str = Field(min_length=1, max_length=120)
    expiresAt: datetime | None = None


class ServiceApiKeySummary(ApiModel):
    id: str
    name: str
    keyPrefix: str
    scopes: list[Literal["hospitals:read"]]
    status: Literal["active", "expired", "revoked"]
    expiresAt: datetime | None = None
    lastUsedAt: datetime | None = None
    createdBy: str
    createdAt: datetime
    revokedAt: datetime | None = None


class ServiceApiKeyCreated(ApiModel):
    key: ServiceApiKeySummary
    apiKey: str
