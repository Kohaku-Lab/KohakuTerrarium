import { beforeEach, describe, expect, it, vi } from "vitest"
import { createPinia, setActivePinia } from "pinia"

vi.mock("@/features/accounts/store/authApi", () => {
  const authApi = {
    listUsers: vi.fn(),
    createUser: vi.fn(),
    patchUser: vi.fn(),
    deleteUser: vi.fn(),
    listInvitations: vi.fn(),
    createInvitation: vi.fn(),
    revokeInvitation: vi.fn(),
    tokenStatus: vi.fn(),
    rotateHostToken: vi.fn(),
    rotateAdminToken: vi.fn(),
  }
  return { authApi, default: authApi }
})

import { authApi } from "@/features/accounts/store/authApi"
import { _resetHostsStorageForTests, useHostsStore } from "@/platform/hosts/hosts.js"
import { useAdminStore } from "./admin.js"

let storage

beforeEach(() => {
  storage = new Map()
  vi.stubGlobal("localStorage", {
    getItem: (key) => (storage.has(key) ? storage.get(key) : null),
    setItem: (key, value) => storage.set(key, String(value)),
    removeItem: (key) => storage.delete(key),
    clear: () => storage.clear(),
  })
  _resetHostsStorageForTests()
  setActivePinia(createPinia())
  for (const fn of Object.values(authApi)) fn.mockReset()
})

describe("admin store — token rotation keeps the client in sync", () => {
  it("rotateHostToken writes the new token onto the active remote host", async () => {
    const hosts = useHostsStore()
    const id = hosts.addHost({ name: "X", url: "http://kt", token: "old-host" })
    hosts.setActive(id)
    authApi.rotateHostToken.mockResolvedValueOnce({ token: "new-host", field: "host_token" })
    authApi.tokenStatus.mockResolvedValueOnce({
      host_token: { enabled: true, tail: "w-host" },
      admin_token: { enabled: false, tail: "" },
    })
    const admin = useAdminStore()
    const res = await admin.rotateHostToken()
    expect(res.token).toBe("new-host")
    // Critical: local L2 token updated so the operator isn't locked out.
    expect(hosts.activeHost.token).toBe("new-host")
    expect(admin.tokenStatus.host_token.tail).toBe("w-host")
  })

  it("rotateAdminToken writes the new admin token onto the active host", async () => {
    const hosts = useHostsStore()
    const id = hosts.addHost({ name: "X", url: "http://kt", adminToken: "old-admin" })
    hosts.setActive(id)
    authApi.rotateAdminToken.mockResolvedValueOnce({ token: "new-admin", field: "admin_token" })
    authApi.tokenStatus.mockResolvedValueOnce({
      host_token: { enabled: false, tail: "" },
      admin_token: { enabled: true, tail: "-admin" },
    })
    const admin = useAdminStore()
    await admin.rotateAdminToken()
    expect(hosts.activeHost.adminToken).toBe("new-admin")
  })

  it("rotateHostToken keeps the new token of the page's own server", async () => {
    authApi.rotateHostToken.mockResolvedValueOnce({ token: "new-host", field: "host_token" })
    authApi.tokenStatus.mockResolvedValueOnce({
      host_token: { enabled: true, tail: "w-host" },
      admin_token: { enabled: false, tail: "" },
    })
    const admin = useAdminStore()
    await admin.rotateHostToken()
    expect(useHostsStore().loginHost.token).toBe("new-host")
  })
})
