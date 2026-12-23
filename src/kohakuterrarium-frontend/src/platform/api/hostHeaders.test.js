import { beforeEach, describe, expect, it, vi } from "vitest"

const state = vi.hoisted(() => ({
  activeHost: null,
  sent: [],
  get loginHost() {
    return this.activeHost || { id: null, url: "http://page", token: "OWN" }
  },
}))
vi.mock("@/platform/hosts/hosts", () => ({ useHostsStore: () => state }))
vi.mock("axios", async (original) => {
  const { default: axios } = await original()
  const create = (options) =>
    axios.create({
      ...options,
      adapter: async (config) => {
        state.sent.push(config)
        return { data: {}, status: 200, headers: {}, config }
      },
    })
  return { default: { ...axios, create } }
})

import { appUpdateAPI } from "@/features/shell/update/appUpdateApi"
import { hostHeaders } from "./hostHeaders"
import { metaAPI } from "@/features/studio/api/api"

const REMOTE = { url: "http://kt.lan:8001", token: "HOST", adminToken: "ADMIN", userToken: "USER" }

describe("hostHeaders", () => {
  beforeEach(() => {
    state.sent = []
  })

  it("gives each credential its own header and leaves out missing ones", () => {
    expect(hostHeaders(REMOTE)).toEqual({
      "X-KT-Host-Token": "HOST",
      "X-Admin-Token": "ADMIN",
      Authorization: "Bearer USER",
    })
    expect(hostHeaders({ token: "HOST" })).toEqual({ "X-KT-Host-Token": "HOST" })
    expect(hostHeaders(null)).toEqual({})
  })

  it.each([
    ["app update", () => appUpdateAPI.getState(), "/api/app/state"],
    ["studio", () => metaAPI.health(), "/api/studio/meta/health"],
  ])(
    "is sent by the %s client to the host it talks to, the page's own by a relative address",
    async (_name, call, path) => {
      state.activeHost = REMOTE
      await call()
      state.activeHost = null
      await call()
      const [remote, local] = state.sent
      expect(remote.url).toBe(`http://kt.lan:8001${path}`)
      expect(remote.headers).toMatchObject(hostHeaders(REMOTE))
      expect(local.url).toBe(path)
      expect(local.headers["X-KT-Host-Token"]).toBe("OWN")
      expect(local.headers.Authorization).toBeUndefined()
    },
  )
})
