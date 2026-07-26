import type {
  AdminHospital,
  AdminHospitalPage,
  HospitalWrite,
  Problem,
  ServiceApiKey,
  ServiceApiKeyCreated,
} from "@/lib/types"

const ADMIN_KEY_STORAGE = "ohdb-admin-key"

export class ApiError extends Error {
  status: number
  code?: string

  constructor(status: number, problem: Problem) {
    super(problem.detail || problem.title || `请求失败（${status}）`)
    this.name = "ApiError"
    this.status = status
    this.code = problem.code
  }
}

export function getAdminKey() {
  return sessionStorage.getItem(ADMIN_KEY_STORAGE) ?? ""
}

export function setAdminKey(value: string) {
  const normalized = value.trim()
  if (normalized) {
    sessionStorage.setItem(ADMIN_KEY_STORAGE, normalized)
  } else {
    sessionStorage.removeItem(ADMIN_KEY_STORAGE)
  }
  window.dispatchEvent(new CustomEvent("ohdb-admin-key-changed"))
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  const key = getAdminKey()
  if (path.startsWith("/v1/admin/") && !key) {
    throw new ApiError(401, {
      code: "admin_key_required",
      detail: "请先连接维护 API。",
    })
  }
  if (key) {
    headers.set("X-OHDB-Admin-Key", key)
  }
  if (init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json")
  }
  const response = await fetch(path, { ...init, headers })
  if (!response.ok) {
    let problem: Problem
    try {
      problem = (await response.json()) as Problem
    } catch {
      problem = { detail: response.statusText }
    }
    throw new ApiError(response.status, problem)
  }
  if (response.status === 204) {
    await response.arrayBuffer()
    return undefined as T
  }
  return (await response.json()) as T
}

export function listHospitals(options?: {
  query?: string
  includeDeleted?: boolean
}) {
  const params = new URLSearchParams({ limit: "100" })
  if (options?.query) params.set("q", options.query)
  if (options?.includeDeleted) params.set("includeDeleted", "true")
  return request<AdminHospitalPage>(`/v1/admin/hospitals?${params.toString()}`)
}

export function getHospital(id: string) {
  return request<AdminHospital>(`/v1/admin/hospitals/${id}`)
}

export function createHospital(payload: HospitalWrite, reason: string) {
  return request<AdminHospital>("/v1/admin/hospitals", {
    method: "POST",
    headers: {
      "Idempotency-Key": crypto.randomUUID(),
      "X-Change-Reason": encodeURIComponent(reason),
    },
    body: JSON.stringify(payload),
  })
}

export function updateHospital(
  id: string,
  recordVersion: number,
  payload: HospitalWrite,
  reason: string
) {
  return request<AdminHospital>(`/v1/admin/hospitals/${id}`, {
    method: "PATCH",
    headers: {
      "If-Match": `"hospital-${id}-${recordVersion}"`,
      "X-Change-Reason": encodeURIComponent(reason),
      "Content-Type": "application/merge-patch+json",
    },
    body: JSON.stringify(payload),
  })
}

export function deleteHospital(
  id: string,
  recordVersion: number,
  reason: string
) {
  return request<void>(`/v1/admin/hospitals/${id}`, {
    method: "DELETE",
    headers: {
      "If-Match": `"hospital-${id}-${recordVersion}"`,
      "X-Change-Reason": encodeURIComponent(reason),
    },
  })
}

export function listServiceApiKeys() {
  return request<ServiceApiKey[]>("/v1/admin/api-keys")
}

export function createServiceApiKey(payload: {
  name: string
  expiresAt: string | null
}) {
  return request<ServiceApiKeyCreated>("/v1/admin/api-keys", {
    method: "POST",
    body: JSON.stringify(payload),
  })
}

export function revokeServiceApiKey(id: string) {
  return request<void>(`/v1/admin/api-keys/${id}`, {
    method: "DELETE",
  })
}
