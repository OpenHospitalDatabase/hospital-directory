import * as React from "react"
import {
  Building2Icon,
  EyeIcon,
  MoreHorizontalIcon,
  PencilIcon,
  PlusIcon,
  SearchIcon,
} from "lucide-react"
import { Link } from "react-router"
import { toast } from "sonner"

import { ApiErrorState, PageLoading } from "@/components/api-state"
import { HospitalFormDialog } from "@/components/hospital-form-dialog"
import { HospitalStatusBadge } from "@/components/status-badge"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import {
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty"
import {
  InputGroup,
  InputGroupAddon,
  InputGroupInput,
} from "@/components/ui/input-group"
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { getHospital, listHospitals } from "@/lib/api"
import type {
  AdminHospital,
  AdminHospitalPage,
} from "@/lib/types"

const allDistricts = "__all__"
const allStatuses = "__all__"
const statusOptions = [
  { value: allStatuses, label: "全部状态" },
  { value: "unknown", label: "待核验" },
  { value: "active", label: "运营中" },
  { value: "merged", label: "已合并" },
  { value: "closed", label: "已关闭" },
  { value: "planned", label: "筹建中" },
]

export function HospitalsPage({
  refreshToken,
  onConnect,
}: {
  refreshToken: number
  onConnect: () => void
}) {
  const [data, setData] = React.useState<AdminHospitalPage>()
  const [error, setError] = React.useState<unknown>()
  const [retry, setRetry] = React.useState(0)
  const [search, setSearch] = React.useState("")
  const [district, setDistrict] = React.useState(allDistricts)
  const [status, setStatus] = React.useState(allStatuses)
  const [formOpen, setFormOpen] = React.useState(false)
  const [editing, setEditing] = React.useState<AdminHospital>()

  const load = React.useCallback(() => {
    listHospitals()
      .then((value) => {
        setData(value)
        setError(undefined)
      })
      .catch((value) => {
        setData(undefined)
        setError(value)
      })
  }, [])

  React.useEffect(() => {
    load()
  }, [load, refreshToken, retry])

  async function edit(id: string) {
    try {
      const item = await getHospital(id)
      setEditing(item)
      setFormOpen(true)
    } catch (value) {
      toast.error(value instanceof Error ? value.message : "无法读取医院详情")
    }
  }

  if (error) {
    return (
      <ApiErrorState
        error={error}
        onRetry={() => setRetry((value) => value + 1)}
        onConnect={onConnect}
      />
    )
  }
  if (!data) return <PageLoading />

  const districts = Array.from(
    new Set(
      data.items
        .map((item) => item.hospital.region.districtName)
        .filter((value): value is string => Boolean(value)),
    ),
  ).sort((left, right) => left.localeCompare(right, "zh-CN"))
  const districtOptions = [
    { value: allDistricts, label: "全部区县" },
    ...districts.map((value) => ({ value, label: value })),
  ]
  const normalized = search.trim().toLocaleLowerCase("zh-CN")
  const items = data.items.filter((item) => {
    const matchesSearch =
      !normalized ||
      item.hospital.canonicalName
        .toLocaleLowerCase("zh-CN")
        .includes(normalized) ||
      item.hospital.registrationNumber?.includes(normalized)
    const matchesDistrict =
      district === allDistricts ||
      item.hospital.region.districtName === district
    const matchesStatus =
      status === allStatuses || item.hospital.status === status
    return matchesSearch && matchesDistrict && matchesStatus
  })

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-sm font-medium text-muted-foreground">
            字典维护
          </p>
          <h1 className="text-2xl font-semibold tracking-tight">医院列表</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            共 {data.items.length} 条北京样例，当前显示 {items.length} 条。
          </p>
        </div>
        <Button
          onClick={() => {
            setEditing(undefined)
            setFormOpen(true)
          }}
        >
          <PlusIcon data-icon="inline-start" />
          新增医院
        </Button>
      </div>
      <div className="grid gap-3 md:grid-cols-[minmax(16rem,1fr)_12rem_12rem]">
        <InputGroup>
          <InputGroupAddon>
            <SearchIcon />
          </InputGroupAddon>
          <InputGroupInput
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="搜索医院名称或登记号"
          />
        </InputGroup>
        <Select
          items={districtOptions}
          value={district}
          onValueChange={(value) => setDistrict(value ?? allDistricts)}
        >
          <SelectTrigger className="w-full">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              {districtOptions.map((option) => (
                <SelectItem key={option.value} value={option.value}>
                  {option.label}
                </SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>
        <Select
          items={statusOptions}
          value={status}
          onValueChange={(value) => setStatus(value ?? allStatuses)}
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
      </div>
      <div className="overflow-hidden rounded-xl border">
        {items.length ? (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>医院名称</TableHead>
                <TableHead>区县</TableHead>
                <TableHead>等级</TableHead>
                <TableHead>登记号</TableHead>
                <TableHead>状态</TableHead>
                <TableHead className="w-12">
                  <span className="sr-only">操作</span>
                </TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {items.map((item) => (
                <TableRow key={item.hospital.id}>
                  <TableCell className="max-w-80 font-medium">
                    <Link
                      to={`/hospitals/${item.hospital.id}`}
                      className="block truncate hover:underline"
                    >
                      {item.hospital.canonicalName}
                    </Link>
                  </TableCell>
                  <TableCell>
                    {item.hospital.region.districtName ?? "—"}
                  </TableCell>
                  <TableCell>{item.hospital.grade?.label ?? "—"}</TableCell>
                  <TableCell className="font-mono text-xs">
                    {item.hospital.registrationNumber ?? "—"}
                  </TableCell>
                  <TableCell>
                    <HospitalStatusBadge status={item.hospital.status} />
                  </TableCell>
                  <TableCell>
                    <DropdownMenu>
                      <DropdownMenuTrigger
                        render={
                          <Button
                            variant="ghost"
                            size="icon-sm"
                            aria-label={`操作 ${item.hospital.canonicalName}`}
                          />
                        }
                      >
                        <MoreHorizontalIcon />
                      </DropdownMenuTrigger>
                      <DropdownMenuContent align="end">
                        <DropdownMenuItem
                          render={
                            <Link to={`/hospitals/${item.hospital.id}`} />
                          }
                        >
                          <EyeIcon />
                          查看详情
                        </DropdownMenuItem>
                        <DropdownMenuItem
                          onClick={() => void edit(item.hospital.id)}
                        >
                          <PencilIcon />
                          编辑
                        </DropdownMenuItem>
                      </DropdownMenuContent>
                    </DropdownMenu>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        ) : (
          <Empty className="min-h-80">
            <EmptyHeader>
              <EmptyMedia variant="icon">
                <Building2Icon />
              </EmptyMedia>
              <EmptyTitle>没有匹配的医院</EmptyTitle>
              <EmptyDescription>
                调整搜索词或筛选条件后再试。
              </EmptyDescription>
            </EmptyHeader>
          </Empty>
        )}
      </div>
      {formOpen && (
        <HospitalFormDialog
          open={formOpen}
          onOpenChange={setFormOpen}
          item={editing}
          onSaved={() => load()}
        />
      )}
    </div>
  )
}
