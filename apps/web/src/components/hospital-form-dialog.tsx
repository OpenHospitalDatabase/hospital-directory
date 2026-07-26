import * as React from "react"
import { Loader2Icon } from "lucide-react"
import { toast } from "sonner"

import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import {
  Field,
  FieldDescription,
  FieldGroup,
  FieldLabel,
} from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Textarea } from "@/components/ui/textarea"
import { createHospital, updateHospital } from "@/lib/api"
import type {
  AdminHospital,
  HospitalStatus,
  HospitalWrite,
} from "@/lib/types"

const statusOptions = [
  { value: "unknown", label: "待核验" },
  { value: "active", label: "运营中" },
  { value: "merged", label: "已合并" },
  { value: "closed", label: "已关闭" },
  { value: "planned", label: "筹建中" },
]

type FormState = {
  canonicalName: string
  registrationNumber: string
  institutionCode: string
  districtName: string
  gradeLabel: string
  status: HospitalStatus
  address: string
  aliases: string
  website: string
  sourceName: string
  sourceUrl: string
  dataAsOf: string
  changeReason: string
}

function initialState(item?: AdminHospital): FormState {
  const hospital = item?.hospital
  const source = hospital?.provenance.sources[0]
  const website = hospital?.channels.find(
    (channel) => channel.type === "official_website",
  )
  return {
    canonicalName: hospital?.canonicalName ?? "",
    registrationNumber: hospital?.registrationNumber ?? "",
    institutionCode: hospital?.institutionCode ?? "",
    districtName: hospital?.region.districtName ?? "",
    gradeLabel: hospital ? (hospital.grade?.label ?? "") : "三级甲等",
    status: hospital?.status ?? "unknown",
    address:
      (hospital?.extensions.officialAddressText as string | undefined) ??
      hospital?.mainCampusAddress ??
      "",
    aliases: hospital?.aliases.map((alias) => alias.name).join("\n") ?? "",
    website: website?.value ?? "",
    sourceName: source?.name ?? "人工维护",
    sourceUrl: source?.url ?? "",
    dataAsOf: source?.dataAsOf ?? new Date().toISOString().slice(0, 10),
    changeReason: item ? "更新医院基础信息" : "新增医院基础信息",
  }
}

export function HospitalFormDialog({
  open,
  onOpenChange,
  item,
  onSaved,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  item?: AdminHospital
  onSaved: (item: AdminHospital) => void
}) {
  const [form, setForm] = React.useState<FormState>(() => initialState(item))
  const [saving, setSaving] = React.useState(false)

  function update<Key extends keyof FormState>(key: Key, value: FormState[Key]) {
    setForm((current) => ({ ...current, [key]: value }))
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault()
    setSaving(true)
    const existing = item?.hospital
    const existingWebsite = existing?.channels.find(
      (channel) => channel.type === "official_website",
    )
    const aliases = form.aliases
      .split(/\r?\n/)
      .map((name) => name.trim())
      .filter(Boolean)
      .map((name) => ({ name, type: "alias" as const }))
    const otherChannels =
      existing?.channels.filter(
        (channel) => channel.type !== "official_website",
      ) ?? []
    const channels = form.website.trim()
      ? [
          ...otherChannels,
          {
            type: "official_website" as const,
            label: existingWebsite?.label ?? "待核验官网",
            value: form.website.trim(),
            official: existingWebsite?.official ?? false,
            status: existingWebsite?.status ?? ("suspected" as const),
          },
        ]
      : otherChannels
    const extensions = {
      ...(existing?.extensions ?? {}),
      officialAddressText: form.address.trim(),
    }
    const sourceFields = [
      "canonicalName",
      "institutionCode",
      "registrationNumber",
      "region",
      "grade",
      "status",
      "aliases",
      "channels",
      "extensions.officialAddressText",
    ]
    const payload: HospitalWrite = {
      canonicalName: form.canonicalName.trim(),
      institutionCode: form.institutionCode.trim() || null,
      registrationNumber: form.registrationNumber.trim() || null,
      region: {
        provinceCode: existing?.region.provinceCode ?? null,
        provinceName: "北京市",
        cityCode: existing?.region.cityCode ?? null,
        cityName: "北京市",
        districtCode: existing?.region.districtCode ?? null,
        districtName: form.districtName.trim() || null,
      },
      grade: form.gradeLabel.trim()
        ? {
            level: form.gradeLabel.includes("三级") ? "三级" : null,
            class: form.gradeLabel.includes("甲") ? "甲等" : null,
            label: form.gradeLabel.trim(),
          }
        : null,
      status: form.status,
      aliases,
      campuses: existing?.campuses ?? [],
      channels,
      extensions,
      provenance: {
        reviewStatus: "pending",
        sources: [
          {
            name: form.sourceName.trim(),
            url: form.sourceUrl.trim(),
            collectedAt: new Date().toISOString(),
            dataAsOf: form.dataAsOf || null,
            fields: sourceFields,
          },
        ],
      },
    }
    try {
      const saved = item
        ? await updateHospital(
            item.hospital.id,
            item.recordVersion,
            payload,
            form.changeReason.trim(),
          )
        : await createHospital(payload, form.changeReason.trim())
      toast.success(item ? "医院信息已更新" : "医院已创建")
      onSaved(saved)
      onOpenChange(false)
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "保存失败")
    } finally {
      setSaving(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[92vh] overflow-y-auto sm:max-w-2xl">
        <form onSubmit={submit}>
          <DialogHeader>
            <DialogTitle>{item ? "编辑医院" : "新增医院"}</DialogTitle>
            <DialogDescription>
              稳定字段写入关系型列，暂不稳定的地址等内容保留在扩展字段中。
            </DialogDescription>
          </DialogHeader>
          <FieldGroup className="py-5">
            <div className="grid gap-4 md:grid-cols-2">
              <Field className="md:col-span-2">
                <FieldLabel htmlFor="canonical-name">标准名称</FieldLabel>
                <Input
                  id="canonical-name"
                  value={form.canonicalName}
                  onChange={(event) =>
                    update("canonicalName", event.target.value)
                  }
                  required
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="registration-number">登记号</FieldLabel>
                <Input
                  id="registration-number"
                  value={form.registrationNumber}
                  onChange={(event) =>
                    update("registrationNumber", event.target.value)
                  }
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="institution-code">机构代码</FieldLabel>
                <Input
                  id="institution-code"
                  value={form.institutionCode}
                  onChange={(event) =>
                    update("institutionCode", event.target.value)
                  }
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="district-name">区县</FieldLabel>
                <Input
                  id="district-name"
                  value={form.districtName}
                  onChange={(event) =>
                    update("districtName", event.target.value)
                  }
                  placeholder="例如：东城区"
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="grade-label">医院等级</FieldLabel>
                <Input
                  id="grade-label"
                  value={form.gradeLabel}
                  onChange={(event) =>
                    update("gradeLabel", event.target.value)
                  }
                />
              </Field>
              <Field>
                <FieldLabel>运营状态</FieldLabel>
                <Select
                  items={statusOptions}
                  value={form.status}
                  onValueChange={(value) =>
                    update("status", value as HospitalStatus)
                  }
                >
                  <SelectTrigger className="w-full">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectGroup>
                      {statusOptions.map((option) => (
                        <SelectItem key={option.value} value={option.value}>
                          {option.label}
                        </SelectItem>
                      ))}
                    </SelectGroup>
                  </SelectContent>
                </Select>
              </Field>
              <Field>
                <FieldLabel htmlFor="website">医院官网</FieldLabel>
                <Input
                  id="website"
                  type="url"
                  value={form.website}
                  onChange={(event) => update("website", event.target.value)}
                  placeholder="https://"
                />
              </Field>
              <Field className="md:col-span-2">
                <FieldLabel htmlFor="official-address">官方地址文本</FieldLabel>
                <Textarea
                  id="official-address"
                  value={form.address}
                  onChange={(event) => update("address", event.target.value)}
                  rows={3}
                />
                <FieldDescription>
                  当前地址结构尚未完全稳定，先写入 extensions。
                </FieldDescription>
              </Field>
              <Field className="md:col-span-2">
                <FieldLabel htmlFor="aliases">别名</FieldLabel>
                <Textarea
                  id="aliases"
                  value={form.aliases}
                  onChange={(event) => update("aliases", event.target.value)}
                  rows={3}
                  placeholder="每行一个别名"
                />
              </Field>
            </div>
            <div className="rounded-xl border bg-muted/30 p-4">
              <FieldGroup>
                <div className="grid gap-4 md:grid-cols-2">
                  <Field>
                    <FieldLabel htmlFor="source-name">来源名称</FieldLabel>
                    <Input
                      id="source-name"
                      value={form.sourceName}
                      onChange={(event) =>
                        update("sourceName", event.target.value)
                      }
                      required
                    />
                  </Field>
                  <Field>
                    <FieldLabel htmlFor="data-as-of">数据日期</FieldLabel>
                    <Input
                      id="data-as-of"
                      type="date"
                      value={form.dataAsOf}
                      onChange={(event) =>
                        update("dataAsOf", event.target.value)
                      }
                    />
                  </Field>
                  <Field className="md:col-span-2">
                    <FieldLabel htmlFor="source-url">来源链接</FieldLabel>
                    <Input
                      id="source-url"
                      type="url"
                      value={form.sourceUrl}
                      onChange={(event) =>
                        update("sourceUrl", event.target.value)
                      }
                      placeholder="粘贴能证明这些字段的页面链接"
                      required
                    />
                  </Field>
                  <Field className="md:col-span-2">
                    <FieldLabel htmlFor="change-reason">变更原因</FieldLabel>
                    <Input
                      id="change-reason"
                      value={form.changeReason}
                      onChange={(event) =>
                        update("changeReason", event.target.value)
                      }
                      required
                    />
                  </Field>
                </div>
              </FieldGroup>
            </div>
          </FieldGroup>
          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              onClick={() => onOpenChange(false)}
              disabled={saving}
            >
              取消
            </Button>
            <Button type="submit" disabled={saving}>
              {saving && (
                <Loader2Icon data-icon="inline-start" className="animate-spin" />
              )}
              {saving ? "保存中" : "保存"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
