import { Badge } from "@/components/ui/badge"
import type { HospitalStatus, ReviewStatus } from "@/lib/types"

const hospitalLabels: Record<HospitalStatus, string> = {
  active: "运营中",
  merged: "已合并",
  closed: "已关闭",
  planned: "筹建中",
  unknown: "待核验",
}
const reviewLabels: Record<ReviewStatus, string> = {
  pending: "待审核",
  accepted: "已采纳",
  rejected: "已拒绝",
  conflicted: "有冲突",
  stale: "已过期",
}

export function HospitalStatusBadge({ status }: { status: HospitalStatus }) {
  return (
    <Badge variant={status === "active" ? "default" : "secondary"}>
      {hospitalLabels[status]}
    </Badge>
  )
}

export function ReviewStatusBadge({ status }: { status: ReviewStatus }) {
  const variant =
    status === "accepted"
      ? "default"
      : status === "conflicted" || status === "rejected"
        ? "destructive"
        : "secondary"
  return <Badge variant={variant}>{reviewLabels[status]}</Badge>
}
