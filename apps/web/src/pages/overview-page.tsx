import * as React from "react"
import {
  Building2Icon,
  CheckCircle2Icon,
  MapPinnedIcon,
  SearchCheckIcon,
} from "lucide-react"
import { Link } from "react-router"

import { ApiErrorState, PageLoading } from "@/components/api-state"
import { HospitalStatusBadge } from "@/components/status-badge"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { listHospitals } from "@/lib/api"
import type { AdminHospitalPage } from "@/lib/types"

const metricDefinitions = [
  {
    key: "total",
    label: "北京样例医院",
    description: "当前隔离开发库",
    icon: Building2Icon,
  },
  {
    key: "districts",
    label: "覆盖区县",
    description: "按区县名称去重",
    icon: MapPinnedIcon,
  },
  {
    key: "verified",
    label: "有核验时间",
    description: "保留来源时间戳",
    icon: CheckCircle2Icon,
  },
  {
    key: "pending",
    label: "状态待核验",
    description: "需要继续人工审核",
    icon: SearchCheckIcon,
  },
] as const

export function OverviewPage({
  refreshToken,
  onConnect,
}: {
  refreshToken: number
  onConnect: () => void
}) {
  const [data, setData] = React.useState<AdminHospitalPage>()
  const [error, setError] = React.useState<unknown>()
  const [retry, setRetry] = React.useState(0)

  React.useEffect(() => {
    let active = true
    listHospitals()
      .then((value) => {
        if (active) {
          setData(value)
          setError(undefined)
        }
      })
      .catch((value) => {
        if (active) {
          setData(undefined)
          setError(value)
        }
      })
    return () => {
      active = false
    }
  }, [refreshToken, retry])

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

  const values = {
    total: data.items.length,
    districts: new Set(
      data.items
        .map((item) => item.hospital.region.districtName)
        .filter(Boolean),
    ).size,
    verified: data.items.filter((item) => item.hospital.lastVerifiedAt).length,
    pending: data.items.filter(
      (item) => item.hospital.status === "unknown",
    ).length,
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <p className="text-sm font-medium text-muted-foreground">
          北京数据验证切片
        </p>
        <h1 className="text-2xl font-semibold tracking-tight">数据概览</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          这里展示的是 30 家北京官方来源样例，不代表已公开发布的数据集。
        </p>
      </div>
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {metricDefinitions.map((metric) => (
          <Card key={metric.key}>
            <CardHeader>
              <CardDescription>{metric.label}</CardDescription>
              <CardTitle className="text-3xl tabular-nums">
                {values[metric.key]}
              </CardTitle>
              <CardAction className="rounded-lg bg-muted p-2 text-muted-foreground">
                <metric.icon />
              </CardAction>
            </CardHeader>
            <CardContent className="text-xs text-muted-foreground">
              {metric.description}
            </CardContent>
          </Card>
        ))}
      </div>
      <Card>
        <CardHeader>
          <CardTitle>样例医院</CardTitle>
          <CardDescription>
            用于验证搜索、详情、来源追溯和维护流程。
          </CardDescription>
          <CardAction>
            <Button
              variant="outline"
              nativeButton={false}
              render={<Link to="/hospitals" />}
            >
              查看全部
            </Button>
          </CardAction>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>医院名称</TableHead>
                <TableHead>区县</TableHead>
                <TableHead>等级</TableHead>
                <TableHead>状态</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.items.slice(0, 6).map((item) => (
                <TableRow key={item.hospital.id}>
                  <TableCell className="font-medium">
                    <Link
                      to={`/hospitals/${item.hospital.id}`}
                      className="hover:underline"
                    >
                      {item.hospital.canonicalName}
                    </Link>
                  </TableCell>
                  <TableCell>
                    {item.hospital.region.districtName ?? "—"}
                  </TableCell>
                  <TableCell>{item.hospital.grade?.label ?? "—"}</TableCell>
                  <TableCell>
                    <HospitalStatusBadge status={item.hospital.status} />
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  )
}
