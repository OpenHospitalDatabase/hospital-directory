import * as React from "react"
import {
  BookOpenIcon,
  CheckIcon,
  ClipboardIcon,
  ExternalLinkIcon,
  KeyRoundIcon,
  Loader2Icon,
  PlusIcon,
  ShieldCheckIcon,
  ShieldOffIcon,
  TerminalIcon,
  TriangleAlertIcon,
} from "lucide-react"
import { toast } from "sonner"

import { ApiErrorState, PageLoading } from "@/components/api-state"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogMedia,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { Badge } from "@/components/ui/badge"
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
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import {
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty"
import {
  Field,
  FieldDescription,
  FieldGroup,
  FieldLabel,
} from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import {
  InputGroup,
  InputGroupAddon,
  InputGroupButton,
  InputGroupInput,
} from "@/components/ui/input-group"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import {
  createServiceApiKey,
  listServiceApiKeys,
  revokeServiceApiKey,
} from "@/lib/api"
import type {
  ServiceApiKey,
  ServiceApiKeyCreated,
  ServiceApiKeyStatus,
} from "@/lib/types"

const serviceBaseUrl =
  import.meta.env.VITE_OHDB_SERVICE_API_BASE_URL ?? "http://127.0.0.1:8000"

const queryParameters = [
  ["q", "否", "按医院标准名称或别名模糊查询", "协和"],
  ["provinceCode", "否", "省级行政区划代码", "110000"],
  ["cityCode", "否", "市级行政区划代码", "110100"],
  ["districtCode", "否", "区县行政区划代码", "110101"],
  ["grade", "否", "医院等级标签精确筛选", "三级甲等"],
  ["cursor", "否", "上一页返回的 nextCursor", "MTA="],
  ["limit", "否", "每页数量，范围 1–100，默认 50", "20"],
]

const responseExample = `{
  "items": [
    {
      "id": "54fc797a-f519-5d32-99b4-6378ff70d168",
      "canonicalName": "北京协和医院",
      "region": {
        "provinceName": "北京市",
        "districtName": "东城区"
      },
      "grade": { "label": "三级甲等" },
      "status": "active"
    }
  ],
  "page": {
    "limit": 20,
    "nextCursor": null
  }
}`

function formatDate(value: string | null) {
  if (!value) return "—"
  return new Intl.DateTimeFormat("zh-CN", {
    dateStyle: "medium",
    timeStyle: "short",
    hour12: false,
  }).format(new Date(value))
}

function statusPresentation(status: ServiceApiKeyStatus) {
  if (status === "active") {
    return { label: "有效", variant: "secondary" as const }
  }
  if (status === "expired") {
    return { label: "已过期", variant: "outline" as const }
  }
  return { label: "已吊销", variant: "destructive" as const }
}

async function copyText(value: string, message = "已复制") {
  await navigator.clipboard.writeText(value)
  toast.success(message)
}

function CodeBlock({ code, label }: { code: string; label: string }) {
  const [copied, setCopied] = React.useState(false)

  async function copy() {
    await copyText(code)
    setCopied(true)
    window.setTimeout(() => setCopied(false), 1500)
  }

  return (
    <div className="overflow-hidden rounded-lg border bg-muted/40">
      <div className="flex items-center justify-between gap-3 border-b px-3 py-2">
        <span className="text-xs font-medium text-muted-foreground">
          {label}
        </span>
        <Button variant="ghost" size="xs" onClick={() => void copy()}>
          {copied ? (
            <CheckIcon data-icon="inline-start" />
          ) : (
            <ClipboardIcon data-icon="inline-start" />
          )}
          {copied ? "已复制" : "复制"}
        </Button>
      </div>
      <pre className="max-h-80 overflow-y-auto p-3 font-mono text-xs leading-relaxed break-all whitespace-pre-wrap">
        {code}
      </pre>
    </div>
  )
}

function ApiGuide() {
  const curlExample = `curl "${serviceBaseUrl}/v1/hospitals?q=协和&limit=20" \\\n  -H "Authorization: Bearer <YOUR_API_KEY>"`

  return (
    <div className="flex flex-col gap-5">
      <Alert>
        <ShieldCheckIcon />
        <AlertTitle>查询接口使用独立的服务 API Key</AlertTitle>
        <AlertDescription>
          在请求头中发送 Authorization: Bearer
          &lt;API_KEY&gt;。管理员密钥只用于维护数据和管理服务密钥，请勿作为查询凭据分发。
        </AlertDescription>
      </Alert>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <TerminalIcon className="size-4" />
              查询医院列表
            </CardTitle>
            <CardDescription>
              GET /v1/hospitals · 支持名称、行政区划、等级和游标筛选
            </CardDescription>
          </CardHeader>
          <CardContent>
            <CodeBlock code={curlExample} label="cURL 请求" />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <BookOpenIcon className="size-4" />
              查询单个医院
            </CardTitle>
            <CardDescription>
              GET /v1/hospitals/&#123;hospitalId&#125; ·
              返回院区、渠道和来源信息
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-3">
            <div className="rounded-lg border bg-muted/40 p-3 font-mono text-xs break-all">
              {serviceBaseUrl}/v1/hospitals/&#123;hospitalId&#125;
            </div>
            <p className="text-sm text-muted-foreground">
              成功响应同时包含 OHDB-Data-Version 和 OHDB-Schema-Version
              响应头，便于调用方追踪数据与结构版本。
            </p>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>列表查询参数</CardTitle>
          <CardDescription>
            参数可以组合使用；省市区代码采用国家统计用行政区划代码。
          </CardDescription>
        </CardHeader>
        <CardContent className="px-0">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="pl-4">参数</TableHead>
                <TableHead>必填</TableHead>
                <TableHead>说明</TableHead>
                <TableHead className="pr-4">示例</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {queryParameters.map(([name, required, description, example]) => (
                <TableRow key={name}>
                  <TableCell className="pl-4 font-mono text-xs">
                    {name}
                  </TableCell>
                  <TableCell>{required}</TableCell>
                  <TableCell className="min-w-64 whitespace-normal">
                    {description}
                  </TableCell>
                  <TableCell className="pr-4 font-mono text-xs">
                    {example}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>200 响应示例</CardTitle>
            <CardDescription>
              列表使用游标分页，继续查询时传回 nextCursor。
            </CardDescription>
          </CardHeader>
          <CardContent>
            <CodeBlock code={responseExample} label="application/json" />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>常见错误</CardTitle>
            <CardDescription>
              错误响应统一使用 application/problem+json。
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="overflow-hidden rounded-lg border">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>状态码</TableHead>
                    <TableHead>错误码</TableHead>
                    <TableHead>含义</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  <TableRow>
                    <TableCell>400</TableCell>
                    <TableCell className="font-mono text-xs">
                      invalid_cursor
                    </TableCell>
                    <TableCell>游标格式无效</TableCell>
                  </TableRow>
                  <TableRow>
                    <TableCell>401</TableCell>
                    <TableCell className="font-mono text-xs">
                      service_key_required
                    </TableCell>
                    <TableCell>未携带服务密钥</TableCell>
                  </TableRow>
                  <TableRow>
                    <TableCell>401</TableCell>
                    <TableCell className="font-mono text-xs">
                      service_key_invalid
                    </TableCell>
                    <TableCell>密钥无效、过期或已吊销</TableCell>
                  </TableRow>
                  <TableRow>
                    <TableCell>404</TableCell>
                    <TableCell className="font-mono text-xs">
                      hospital_not_found
                    </TableCell>
                    <TableCell>医院不存在</TableCell>
                  </TableRow>
                  <TableRow>
                    <TableCell>422</TableCell>
                    <TableCell className="font-mono text-xs">
                      validation_failed
                    </TableCell>
                    <TableCell>参数未通过校验</TableCell>
                  </TableRow>
                </TableBody>
              </Table>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  )
}

function CreateKeyDialog({
  open,
  onOpenChange,
  onCreated,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  onCreated: (created: ServiceApiKeyCreated) => void
}) {
  const [name, setName] = React.useState("")
  const [expiresAt, setExpiresAt] = React.useState("")
  const [saving, setSaving] = React.useState(false)

  async function submit(event: React.FormEvent) {
    event.preventDefault()
    setSaving(true)
    try {
      const created = await createServiceApiKey({
        name: name.trim(),
        expiresAt: expiresAt ? new Date(expiresAt).toISOString() : null,
      })
      setName("")
      setExpiresAt("")
      onOpenChange(false)
      onCreated(created)
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "生成密钥失败")
    } finally {
      setSaving(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <form onSubmit={submit}>
          <DialogHeader>
            <DialogTitle>生成服务 API Key</DialogTitle>
            <DialogDescription>
              为调用方创建只读医院查询凭据。创建后明文仅显示一次。
            </DialogDescription>
          </DialogHeader>
          <FieldGroup className="py-5">
            <Field>
              <FieldLabel htmlFor="service-key-name">密钥名称</FieldLabel>
              <Input
                id="service-key-name"
                value={name}
                onChange={(event) => setName(event.target.value)}
                placeholder="例如：北京数据验证脚本"
                maxLength={120}
                required
                autoFocus
              />
              <FieldDescription>
                使用能识别调用方或用途的名称，便于后续吊销。
              </FieldDescription>
            </Field>
            <Field>
              <FieldLabel htmlFor="service-key-expiration">
                过期时间（可选）
              </FieldLabel>
              <Input
                id="service-key-expiration"
                type="datetime-local"
                value={expiresAt}
                onChange={(event) => setExpiresAt(event.target.value)}
              />
              <FieldDescription>
                留空表示长期有效；仍可随时从列表中吊销。
              </FieldDescription>
            </Field>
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
            <Button type="submit" disabled={saving || !name.trim()}>
              {saving && (
                <Loader2Icon
                  data-icon="inline-start"
                  className="animate-spin"
                />
              )}
              {saving ? "生成中" : "生成密钥"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

function GeneratedKeyDialog({
  created,
  onClose,
}: {
  created?: ServiceApiKeyCreated
  onClose: () => void
}) {
  const [copied, setCopied] = React.useState(false)
  const apiKey = created?.apiKey ?? ""

  async function copy() {
    await copyText(apiKey, "API Key 已复制")
    setCopied(true)
  }

  return (
    <Dialog
      open={Boolean(created)}
      onOpenChange={(open) => {
        if (!open) onClose()
      }}
    >
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>API Key 已生成</DialogTitle>
          <DialogDescription>
            请现在复制并存入调用方的安全配置中。
          </DialogDescription>
        </DialogHeader>
        <Alert>
          <TriangleAlertIcon />
          <AlertTitle>明文只显示这一次</AlertTitle>
          <AlertDescription>
            服务端仅保存带 pepper 的 SHA-256
            哈希。关闭窗口后无法再次查看，只能吊销后重新生成。
          </AlertDescription>
        </Alert>
        <Field>
          <FieldLabel htmlFor="generated-service-key">
            {created?.key.name ?? "服务 API Key"}
          </FieldLabel>
          <InputGroup>
            <InputGroupInput
              id="generated-service-key"
              value={apiKey}
              readOnly
              className="font-mono text-xs"
            />
            <InputGroupAddon align="inline-end">
              <InputGroupButton
                size="icon-xs"
                aria-label="复制 API Key"
                onClick={() => void copy()}
              >
                {copied ? <CheckIcon /> : <ClipboardIcon />}
              </InputGroupButton>
            </InputGroupAddon>
          </InputGroup>
        </Field>
        <DialogFooter>
          <Button onClick={onClose} disabled={!copied}>
            我已安全保存
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

function ApiKeyManagement({
  keys,
  error,
  onConnect,
  onRetry,
  onChanged,
}: {
  keys?: ServiceApiKey[]
  error?: unknown
  onConnect: () => void
  onRetry: () => void
  onChanged: () => void
}) {
  const [createOpen, setCreateOpen] = React.useState(false)
  const [created, setCreated] = React.useState<ServiceApiKeyCreated>()
  const [revoking, setRevoking] = React.useState<ServiceApiKey>()
  const [revokeBusy, setRevokeBusy] = React.useState(false)

  async function revoke() {
    if (!revoking) return
    setRevokeBusy(true)
    try {
      await revokeServiceApiKey(revoking.id)
      toast.success(`已吊销“${revoking.name}”`)
      setRevoking(undefined)
      onChanged()
    } catch (value) {
      toast.error(value instanceof Error ? value.message : "吊销失败")
    } finally {
      setRevokeBusy(false)
    }
  }

  if (error) {
    return (
      <ApiErrorState error={error} onRetry={onRetry} onConnect={onConnect} />
    )
  }
  if (!keys) return <PageLoading />

  const activeCount = keys.filter((key) => key.status === "active").length
  const inactiveCount = keys.length - activeCount

  return (
    <div className="flex flex-col gap-5">
      <div className="grid gap-4 md:grid-cols-3">
        <Card size="sm">
          <CardHeader>
            <CardDescription>密钥总数</CardDescription>
            <CardTitle className="text-2xl">{keys.length}</CardTitle>
          </CardHeader>
        </Card>
        <Card size="sm">
          <CardHeader>
            <CardDescription>当前有效</CardDescription>
            <CardTitle className="text-2xl">{activeCount}</CardTitle>
          </CardHeader>
        </Card>
        <Card size="sm">
          <CardHeader>
            <CardDescription>过期或已吊销</CardDescription>
            <CardTitle className="text-2xl">{inactiveCount}</CardTitle>
          </CardHeader>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>服务 API Key</CardTitle>
          <CardDescription>
            列表只展示非敏感前缀。每个密钥当前仅拥有 hospitals:read 只读权限。
          </CardDescription>
          <CardAction>
            <Button onClick={() => setCreateOpen(true)}>
              <PlusIcon data-icon="inline-start" />
              生成 API Key
            </Button>
          </CardAction>
        </CardHeader>
        <CardContent className="px-0">
          {keys.length ? (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="pl-4">名称</TableHead>
                  <TableHead>密钥前缀</TableHead>
                  <TableHead>权限</TableHead>
                  <TableHead>状态</TableHead>
                  <TableHead>最后使用</TableHead>
                  <TableHead>过期时间</TableHead>
                  <TableHead className="w-20 pr-4">
                    <span className="sr-only">操作</span>
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {keys.map((key) => {
                  const presentation = statusPresentation(key.status)
                  return (
                    <TableRow key={key.id}>
                      <TableCell className="pl-4 font-medium">
                        {key.name}
                        <div className="text-xs font-normal text-muted-foreground">
                          创建于 {formatDate(key.createdAt)}
                        </div>
                      </TableCell>
                      <TableCell className="font-mono text-xs">
                        {key.keyPrefix}…
                      </TableCell>
                      <TableCell>
                        <Badge variant="outline">hospitals:read</Badge>
                      </TableCell>
                      <TableCell>
                        <Badge variant={presentation.variant}>
                          {presentation.label}
                        </Badge>
                      </TableCell>
                      <TableCell>{formatDate(key.lastUsedAt)}</TableCell>
                      <TableCell>
                        {key.expiresAt ? formatDate(key.expiresAt) : "永不过期"}
                      </TableCell>
                      <TableCell className="pr-4 text-right">
                        <Button
                          variant="ghost"
                          size="sm"
                          disabled={key.status !== "active"}
                          onClick={() => setRevoking(key)}
                        >
                          <ShieldOffIcon data-icon="inline-start" />
                          吊销
                        </Button>
                      </TableCell>
                    </TableRow>
                  )
                })}
              </TableBody>
            </Table>
          ) : (
            <Empty className="min-h-64">
              <EmptyHeader>
                <EmptyMedia variant="icon">
                  <KeyRoundIcon />
                </EmptyMedia>
                <EmptyTitle>还没有服务 API Key</EmptyTitle>
                <EmptyDescription>
                  生成第一个密钥后，即可调用医院查询接口。
                </EmptyDescription>
              </EmptyHeader>
            </Empty>
          )}
        </CardContent>
      </Card>

      <CreateKeyDialog
        open={createOpen}
        onOpenChange={setCreateOpen}
        onCreated={(value) => {
          setCreated(value)
          onChanged()
        }}
      />
      <GeneratedKeyDialog
        created={created}
        onClose={() => setCreated(undefined)}
      />
      <AlertDialog
        open={Boolean(revoking)}
        onOpenChange={(open) => {
          if (!open && !revokeBusy) setRevoking(undefined)
        }}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogMedia>
              <ShieldOffIcon />
            </AlertDialogMedia>
            <AlertDialogTitle>吊销这个 API Key？</AlertDialogTitle>
            <AlertDialogDescription>
              “{revoking?.name}”将立即无法访问查询接口。这个操作不可恢复。
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={revokeBusy}>取消</AlertDialogCancel>
            <AlertDialogAction
              variant="destructive"
              disabled={revokeBusy}
              onClick={() => void revoke()}
            >
              {revokeBusy && (
                <Loader2Icon
                  data-icon="inline-start"
                  className="animate-spin"
                />
              )}
              确认吊销
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  )
}

export function ApiServicePage({
  refreshToken,
  onConnect,
}: {
  refreshToken: number
  onConnect: () => void
}) {
  const [keys, setKeys] = React.useState<ServiceApiKey[]>()
  const [error, setError] = React.useState<unknown>()
  const [retry, setRetry] = React.useState(0)

  const load = React.useCallback(() => {
    listServiceApiKeys()
      .then((value) => {
        setKeys(value)
        setError(undefined)
      })
      .catch((value) => {
        setKeys(undefined)
        setError(value)
      })
  }, [])

  React.useEffect(() => {
    load()
  }, [load, refreshToken, retry])

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-sm font-medium text-muted-foreground">开放能力</p>
          <h1 className="text-2xl font-semibold tracking-tight">API 服务</h1>
          <p className="mt-1 max-w-2xl text-sm text-muted-foreground">
            查阅医院查询与筛选接口，管理提供给调用方的只读访问凭据。
          </p>
        </div>
        <Button
          variant="outline"
          nativeButton={false}
          render={
            <a
              href={`${serviceBaseUrl}/docs`}
              target="_blank"
              rel="noreferrer"
            />
          }
        >
          <ExternalLinkIcon data-icon="inline-start" />
          打开 OpenAPI 文档
        </Button>
      </div>

      <Tabs defaultValue="guide">
        <TabsList variant="line">
          <TabsTrigger value="guide">
            <BookOpenIcon data-icon="inline-start" />
            使用说明
          </TabsTrigger>
          <TabsTrigger value="keys">
            <KeyRoundIcon data-icon="inline-start" />
            密钥管理
          </TabsTrigger>
        </TabsList>
        <TabsContent value="guide" className="pt-3">
          <ApiGuide />
        </TabsContent>
        <TabsContent value="keys" className="pt-3">
          <ApiKeyManagement
            keys={keys}
            error={error}
            onConnect={onConnect}
            onRetry={() => setRetry((value) => value + 1)}
            onChanged={load}
          />
        </TabsContent>
      </Tabs>
    </div>
  )
}
