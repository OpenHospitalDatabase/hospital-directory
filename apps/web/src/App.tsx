import * as React from "react"
import { KeyRoundIcon, MoonIcon, ShieldCheckIcon, SunIcon } from "lucide-react"
import { useTheme } from "next-themes"
import { Link, Route, Routes } from "react-router"

import { AdminKeyDialog } from "@/components/admin-key-dialog"
import { PageLoading } from "@/components/api-state"
import { AppSidebar } from "@/components/app-sidebar"
import { Button } from "@/components/ui/button"
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyTitle,
} from "@/components/ui/empty"
import { Separator } from "@/components/ui/separator"
import {
  SidebarInset,
  SidebarProvider,
  SidebarTrigger,
} from "@/components/ui/sidebar"
import { Toaster } from "@/components/ui/sonner"
import { getAdminKey } from "@/lib/api"

const OverviewPage = React.lazy(() =>
  import("@/pages/overview-page").then((module) => ({
    default: module.OverviewPage,
  }))
)
const HospitalsPage = React.lazy(() =>
  import("@/pages/hospitals-page").then((module) => ({
    default: module.HospitalsPage,
  }))
)
const HospitalDetailPage = React.lazy(() =>
  import("@/pages/hospital-detail-page").then((module) => ({
    default: module.HospitalDetailPage,
  }))
)
const ApiServicePage = React.lazy(() =>
  import("@/pages/api-service-page").then((module) => ({
    default: module.ApiServicePage,
  }))
)

function ThemeToggle() {
  const { resolvedTheme, setTheme } = useTheme()
  const dark = resolvedTheme === "dark"
  return (
    <Button
      variant="ghost"
      size="icon-sm"
      aria-label={dark ? "切换为浅色模式" : "切换为深色模式"}
      onClick={() => setTheme(dark ? "light" : "dark")}
    >
      {dark ? <SunIcon /> : <MoonIcon />}
    </Button>
  )
}

function NotFoundPage() {
  return (
    <Empty className="min-h-96 border">
      <EmptyHeader>
        <EmptyTitle>页面不存在</EmptyTitle>
        <EmptyDescription>这个地址不属于当前维护工作台。</EmptyDescription>
      </EmptyHeader>
      <EmptyContent>
        <Button nativeButton={false} render={<Link to="/" />}>
          返回概览
        </Button>
      </EmptyContent>
    </Empty>
  )
}

export function App() {
  const [keyDialogOpen, setKeyDialogOpen] = React.useState(false)
  const [refreshToken, setRefreshToken] = React.useState(0)
  const [connected, setConnected] = React.useState(() => Boolean(getAdminKey()))

  React.useEffect(() => {
    const update = () => setConnected(Boolean(getAdminKey()))
    window.addEventListener("ohdb-admin-key-changed", update)
    return () => window.removeEventListener("ohdb-admin-key-changed", update)
  }, [])

  function connectedAndRefresh() {
    setConnected(Boolean(getAdminKey()))
    setRefreshToken((value) => value + 1)
  }

  return (
    <SidebarProvider>
      <AppSidebar />
      <SidebarInset>
        <header className="sticky top-0 z-10 flex h-14 items-center gap-2 border-b bg-background/90 px-4 backdrop-blur">
          <SidebarTrigger />
          <Separator orientation="vertical" className="h-4" />
          <span className="text-sm font-medium">医院字典维护台</span>
          <div className="ml-auto flex items-center gap-1">
            <Button
              variant={connected ? "ghost" : "outline"}
              size="sm"
              onClick={() => setKeyDialogOpen(true)}
            >
              {connected ? (
                <ShieldCheckIcon data-icon="inline-start" />
              ) : (
                <KeyRoundIcon data-icon="inline-start" />
              )}
              {connected ? "API 已连接" : "连接 API"}
            </Button>
            <ThemeToggle />
          </div>
        </header>
        <div className="flex-1 p-4 md:p-6">
          <React.Suspense fallback={<PageLoading />}>
            <Routes>
              <Route
                path="/"
                element={
                  <OverviewPage
                    refreshToken={refreshToken}
                    onConnect={() => setKeyDialogOpen(true)}
                  />
                }
              />
              <Route
                path="/hospitals"
                element={
                  <HospitalsPage
                    refreshToken={refreshToken}
                    onConnect={() => setKeyDialogOpen(true)}
                  />
                }
              />
              <Route
                path="/hospitals/:hospitalId"
                element={
                  <HospitalDetailPage
                    refreshToken={refreshToken}
                    onConnect={() => setKeyDialogOpen(true)}
                  />
                }
              />
              <Route
                path="/api-service"
                element={
                  <ApiServicePage
                    refreshToken={refreshToken}
                    onConnect={() => setKeyDialogOpen(true)}
                  />
                }
              />
              <Route path="*" element={<NotFoundPage />} />
            </Routes>
          </React.Suspense>
        </div>
      </SidebarInset>
      <AdminKeyDialog
        open={keyDialogOpen}
        onOpenChange={setKeyDialogOpen}
        onSaved={connectedAndRefresh}
      />
      <Toaster richColors closeButton />
    </SidebarProvider>
  )
}

export default App
