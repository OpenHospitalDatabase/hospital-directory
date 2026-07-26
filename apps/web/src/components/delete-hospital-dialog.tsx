import * as React from "react"
import { Loader2Icon, Trash2Icon } from "lucide-react"
import { toast } from "sonner"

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
import { Field, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { deleteHospital } from "@/lib/api"
import type { AdminHospital } from "@/lib/types"

export function DeleteHospitalDialog({
  item,
  open,
  onOpenChange,
  onDeleted,
}: {
  item: AdminHospital
  open: boolean
  onOpenChange: (open: boolean) => void
  onDeleted: () => void
}) {
  const [reason, setReason] = React.useState("移出当前维护目录")
  const [deleting, setDeleting] = React.useState(false)

  async function confirm() {
    setDeleting(true)
    try {
      await deleteHospital(item.hospital.id, item.recordVersion, reason)
      toast.success("医院已软删除，历史记录和来源仍保留")
      onOpenChange(false)
      onDeleted()
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "删除失败")
    } finally {
      setDeleting(false)
    }
  }

  return (
    <AlertDialog open={open} onOpenChange={onOpenChange}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogMedia>
            <Trash2Icon />
          </AlertDialogMedia>
          <AlertDialogTitle>
            软删除“{item.hospital.canonicalName}”？
          </AlertDialogTitle>
          <AlertDialogDescription>
            该记录会从默认列表隐藏，但医院主体、来源证据和变更历史不会被物理删除。
          </AlertDialogDescription>
        </AlertDialogHeader>
        <Field>
          <FieldLabel htmlFor="delete-reason">删除原因</FieldLabel>
          <Input
            id="delete-reason"
            value={reason}
            onChange={(event) => setReason(event.target.value)}
            required
          />
        </Field>
        <AlertDialogFooter>
          <AlertDialogCancel disabled={deleting}>取消</AlertDialogCancel>
          <AlertDialogAction
            variant="destructive"
            onClick={confirm}
            disabled={deleting || reason.trim().length < 3}
          >
            {deleting && (
              <Loader2Icon data-icon="inline-start" className="animate-spin" />
            )}
            确认软删除
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}
