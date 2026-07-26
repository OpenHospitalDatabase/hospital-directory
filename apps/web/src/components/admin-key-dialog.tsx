import * as React from "react"
import { KeyRoundIcon } from "lucide-react"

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
import { getAdminKey, setAdminKey } from "@/lib/api"

export function AdminKeyDialog({
  open,
  onOpenChange,
  onSaved,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  onSaved: () => void
}) {
  const [value, setValue] = React.useState(getAdminKey)

  function save(event: React.FormEvent) {
    event.preventDefault()
    setAdminKey(value)
    onOpenChange(false)
    onSaved()
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <form onSubmit={save}>
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <KeyRoundIcon />
              连接维护 API
            </DialogTitle>
            <DialogDescription>
              密钥只保存在当前浏览器会话中。数据库账号不会进入浏览器。
            </DialogDescription>
          </DialogHeader>
          <FieldGroup className="py-5">
            <Field>
              <FieldLabel htmlFor="admin-key">管理员密钥</FieldLabel>
              <Input
                id="admin-key"
                type="password"
                autoComplete="off"
                value={value}
                onChange={(event) => setValue(event.target.value)}
                placeholder="输入 X-OHDB-Admin-Key"
                required
              />
              <FieldDescription>
                关闭浏览器标签页后会话密钥自动失效。
              </FieldDescription>
            </Field>
          </FieldGroup>
          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              onClick={() => onOpenChange(false)}
            >
              取消
            </Button>
            <Button type="submit">保存并连接</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
