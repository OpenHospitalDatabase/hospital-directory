import { KeyRoundIcon, RefreshCwIcon, TriangleAlertIcon } from "lucide-react"

import { Button } from "@/components/ui/button"
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty"
import { Skeleton } from "@/components/ui/skeleton"
import { ApiError } from "@/lib/api"

export function PageLoading() {
  return (
    <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
      {Array.from({ length: 4 }).map((_, index) => (
        <Skeleton key={index} className="h-32 rounded-xl" />
      ))}
      <Skeleton className="h-80 rounded-xl md:col-span-2 xl:col-span-4" />
    </div>
  )
}
export function ApiErrorState({
  error,
  onRetry,
  onConnect,
}: {
  error: unknown
  onRetry: () => void
  onConnect: () => void
}) {
  const unauthorized = error instanceof ApiError && error.status === 401
  return (
    <Empty className="min-h-96 border">
      <EmptyHeader>
        <EmptyMedia variant="icon">
          {unauthorized ? <KeyRoundIcon /> : <TriangleAlertIcon />}
        </EmptyMedia>
        <EmptyTitle>
          {unauthorized ? "需要连接维护 API" : "暂时无法读取数据"}
        </EmptyTitle>
        <EmptyDescription>
          {unauthorized
            ? "输入当前开发环境的管理员密钥后，即可读取和维护北京样例数据。"
            : error instanceof Error
              ? error.message
              : "请检查 API 服务和数据库连接。"}
        </EmptyDescription>
      </EmptyHeader>
      <EmptyContent className="flex-row justify-center">
        {unauthorized ? (
          <Button onClick={onConnect}>
            <KeyRoundIcon data-icon="inline-start" />
            连接 API
          </Button>
        ) : (
          <Button variant="outline" onClick={onRetry}>
            <RefreshCwIcon data-icon="inline-start" />
            重试
          </Button>
        )}
      </EmptyContent>
    </Empty>
  )
}
