import * as React from "react"
import {
  ExternalLinkIcon,
  FileJsonIcon,
  Globe2Icon,
  PencilIcon,
  Trash2Icon,
} from "lucide-react"
import { Link, useNavigate, useParams } from "react-router"

import { ApiErrorState, PageLoading } from "@/components/api-state"
import { DeleteHospitalDialog } from "@/components/delete-hospital-dialog"
import { HospitalFormDialog } from "@/components/hospital-form-dialog"
import {
  HospitalStatusBadge,
  ReviewStatusBadge,
} from "@/components/status-badge"
import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbLink,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from "@/components/ui/breadcrumb"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { Separator } from "@/components/ui/separator"
import {
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
} from "@/components/ui/tabs"
import { getHospital } from "@/lib/api"
import type { AdminHospital } from "@/lib/types"

function formatDate(value: string | null | undefined) {
  if (!value) return "—"
  return new Intl.DateTimeFormat("zh-CN", {
    dateStyle: "medium",
    timeStyle: value.includes("T") ? "short" : undefined,
  }).format(new Date(value))
}

function Definition({
  label,
  value,
}: {
  label: string
  value: React.ReactNode
}) {
  return (
    <div className="grid gap-1">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="min-w-0 break-words text-sm font-medium">{value || "—"}</dd>
    </div>
  )
}

export function HospitalDetailPage({
  refreshToken,
  onConnect,
}: {
  refreshToken: number
  onConnect: () => void
}) {
  const { hospitalId } = useParams()
  const navigate = useNavigate()
  const [item, setItem] = React.useState<AdminHospital>()
  const [error, setError] = React.useState<unknown>()
  const [retry, setRetry] = React.useState(0)
  const [editOpen, setEditOpen] = React.useState(false)
  const [deleteOpen, setDeleteOpen] = React.useState(false)

  const load = React.useCallback(() => {
    if (!hospitalId) return
    getHospital(hospitalId)
      .then((value) => {
        setItem(value)
        setError(undefined)
      })
      .catch((value) => {
        setItem(undefined)
        setError(value)
      })
  }, [hospitalId])

  React.useEffect(() => {
    load()
  }, [load, refreshToken, retry])

  if (error) {
    return (
      <ApiErrorState
        error={error}
        onRetry={() => setRetry((value) => value + 1)}
        onConnect={onConnect}
      />
    )
  }
  if (!item) return <PageLoading />

  const hospital = item.hospital

  return (
    <div className="flex flex-col gap-6">
      <Breadcrumb>
        <BreadcrumbList>
          <BreadcrumbItem>
            <BreadcrumbLink render={<Link to="/hospitals" />}>
              医院列表
            </BreadcrumbLink>
          </BreadcrumbItem>
          <BreadcrumbSeparator />
          <BreadcrumbItem>
            <BreadcrumbPage>{hospital.canonicalName}</BreadcrumbPage>
          </BreadcrumbItem>
        </BreadcrumbList>
      </Breadcrumb>
      <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
        <div className="min-w-0">
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <HospitalStatusBadge status={hospital.status} />
            <ReviewStatusBadge status={hospital.provenance.reviewStatus} />
            <span className="text-xs text-muted-foreground">
              记录版本 {item.recordVersion}
            </span>
          </div>
          <h1 className="text-2xl font-semibold tracking-tight">
            {hospital.canonicalName}
          </h1>
          <p className="mt-2 max-w-3xl text-sm text-muted-foreground">
            {hospital.mainCampusAddress || "暂未录入地址"}
          </p>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" onClick={() => setEditOpen(true)}>
            <PencilIcon data-icon="inline-start" />
            编辑
          </Button>
          <Button variant="destructive" onClick={() => setDeleteOpen(true)}>
            <Trash2Icon data-icon="inline-start" />
            软删除
          </Button>
        </div>
      </div>
      <Tabs defaultValue="base">
        <TabsList variant="line">
          <TabsTrigger value="base">基础信息</TabsTrigger>
          <TabsTrigger value="sources">
            来源证据（{hospital.provenance.sources.length}）
          </TabsTrigger>
          <TabsTrigger value="extensions">扩展字段</TabsTrigger>
        </TabsList>
        <TabsContent value="base" className="grid gap-4 lg:grid-cols-3">
          <Card className="lg:col-span-2">
            <CardHeader>
              <CardTitle>机构信息</CardTitle>
              <CardDescription>可检索、可约束的稳定核心字段。</CardDescription>
            </CardHeader>
            <CardContent>
              <dl className="grid gap-5 sm:grid-cols-2">
                <Definition label="标准名称" value={hospital.canonicalName} />
                <Definition
                  label="登记号"
                  value={
                    <span className="font-mono text-xs">
                      {hospital.registrationNumber}
                    </span>
                  }
                />
                <Definition label="机构代码" value={hospital.institutionCode} />
                <Definition
                  label="行政区划"
                  value={[
                    hospital.region.provinceName,
                    hospital.region.cityName !== hospital.region.provinceName
                      ? hospital.region.cityName
                      : null,
                    hospital.region.districtName,
                  ]
                    .filter(Boolean)
                    .join(" / ")}
                />
                <Definition label="医院等级" value={hospital.grade?.label} />
                <Definition
                  label="最后核验"
                  value={formatDate(hospital.lastVerifiedAt)}
                />
                <Definition
                  label="更新时间"
                  value={formatDate(hospital.updatedAt)}
                />
                <Definition
                  label="Schema"
                  value={hospital.schemaVersion}
                />
              </dl>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>别名与渠道</CardTitle>
              <CardDescription>
                {hospital.aliases.length} 个别名，{hospital.channels.length} 个渠道。
              </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col gap-4">
              <div className="flex flex-wrap gap-2">
                {hospital.aliases.length
                  ? hospital.aliases.map((alias) => (
                      <span
                        key={`${alias.type}-${alias.name}`}
                        className="rounded-md bg-muted px-2 py-1 text-xs"
                      >
                        {alias.name}
                      </span>
                    ))
                  : "暂无别名"}
              </div>
              <Separator />
              <div className="flex flex-col gap-3">
                {hospital.channels.length ? (
                  hospital.channels.map((channel) => (
                    <a
                      key={`${channel.type}-${channel.value}`}
                      href={
                        channel.type === "phone"
                          ? `tel:${channel.value}`
                          : channel.value
                      }
                      target={
                        channel.type === "official_website"
                          ? "_blank"
                          : undefined
                      }
                      rel="noreferrer"
                      className="flex min-w-0 items-center gap-2 text-sm hover:underline"
                    >
                      <Globe2Icon className="shrink-0" />
                      <span className="truncate">
                        {channel.label || channel.value}
                      </span>
                    </a>
                  ))
                ) : (
                  <span className="text-sm text-muted-foreground">
                    暂无渠道信息
                  </span>
                )}
              </div>
            </CardContent>
          </Card>
          {hospital.campuses.length > 0 && (
            <Card className="lg:col-span-3">
              <CardHeader>
                <CardTitle>院区</CardTitle>
                <CardDescription>
                  结构化院区仍处于样本补充阶段。
                </CardDescription>
              </CardHeader>
              <CardContent className="grid gap-3 md:grid-cols-2">
                {hospital.campuses.map((campus) => (
                  <div key={campus.id} className="rounded-lg border p-4">
                    <p className="font-medium">{campus.name}</p>
                    <p className="mt-1 text-sm text-muted-foreground">
                      {campus.address || "暂无地址"}
                    </p>
                  </div>
                ))}
              </CardContent>
            </Card>
          )}
        </TabsContent>
        <TabsContent value="sources">
          <div className="grid gap-4 lg:grid-cols-2">
            {hospital.provenance.sources.map((source, index) => (
              <Card key={`${source.url}-${index}`}>
                <CardHeader>
                  <CardTitle className="text-base">{source.name}</CardTitle>
                  <CardDescription>
                    采集于 {formatDate(source.collectedAt)}；数据日期{" "}
                    {formatDate(source.dataAsOf)}
                  </CardDescription>
                </CardHeader>
                <CardContent className="flex flex-col gap-4">
                  <div className="flex flex-wrap gap-2">
                    {source.fields.map((field) => (
                      <span
                        key={field}
                        className="rounded-md bg-muted px-2 py-1 font-mono text-xs"
                      >
                        {field}
                      </span>
                    ))}
                  </div>
                  <Button
                    variant="outline"
                    className="self-start"
                    nativeButton={false}
                    render={
                      <a href={source.url} target="_blank" rel="noreferrer" />
                    }
                  >
                    打开来源页面
                    <ExternalLinkIcon data-icon="inline-end" />
                  </Button>
                </CardContent>
              </Card>
            ))}
          </div>
        </TabsContent>
        <TabsContent value="extensions">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <FileJsonIcon />
                JSONB 扩展字段
              </CardTitle>
              <CardDescription>
                尚未稳定、也不需要高频筛选的字段暂存在这里。
              </CardDescription>
            </CardHeader>
            <CardContent>
              <pre className="max-h-[32rem] max-w-full overflow-x-hidden overflow-y-auto whitespace-pre-wrap break-all rounded-xl border bg-muted/50 p-4 font-mono text-xs leading-relaxed">
                {JSON.stringify(hospital.extensions, null, 2)}
              </pre>
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
      {editOpen && (
        <HospitalFormDialog
          open={editOpen}
          onOpenChange={setEditOpen}
          item={item}
          onSaved={(saved) => setItem(saved)}
        />
      )}
      {deleteOpen && (
        <DeleteHospitalDialog
          open={deleteOpen}
          onOpenChange={setDeleteOpen}
          item={item}
          onDeleted={() => navigate("/hospitals")}
        />
      )}
    </div>
  )
}
