import { beforeEach, describe, expect, it, vi } from "vitest"

// authApi rides the shared ``api`` axios instance (which injects the
// per-host base + L2/L3/L4 headers).  Mock that instance so we can
// assert each wrapper hits the right method + path + body.
vi.mock("@/platform/api/api", () => ({
  default: {
    get: vi.fn(),
    post: vi.fn(),
    patch: vi.fn(),
    delete: vi.fn(),
  },
}))

import api from "@/platform/api/api"
import { authApi } from "./authApi.js"

beforeEach(() => {
  api.get.mockReset()
  api.post.mockReset()
  api.patch.mockReset()
  api.delete.mockReset()
})

describe("authApi — admin users", () => {
  it("patchUser only sends provided fields", async () => {
    api.patch.mockResolvedValueOnce({ data: { user: { id: 2, role: "admin" } } })
    await authApi.patchUser(2, { role: "admin" })
    expect(api.patch).toHaveBeenCalledWith("/auth/users/2", { role: "admin" })

    api.patch.mockResolvedValueOnce({ data: { user: { id: 2, is_active: false } } })
    await authApi.patchUser(2, { isActive: false })
    expect(api.patch).toHaveBeenLastCalledWith("/auth/users/2", { is_active: false })
  })
})

describe("authApi — admin invitations", () => {
  it("createInvitation omits expiry when not given", async () => {
    api.post.mockResolvedValueOnce({ data: { token: "t", id: 1, role: "user" } })
    await authApi.createInvitation({ role: "user" })
    expect(api.post).toHaveBeenCalledWith("/auth/invitations", { role: "user" })
  })
})
