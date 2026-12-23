import { flushPromises, mount } from "@vue/test-utils"
import { afterEach, describe, expect, it, vi } from "vitest"

const state = vi.hoisted(() => ({
  activeHost: null,
  get loginHost() {
    return this.activeHost
  },
}))
vi.mock("@/stores/hosts", () => ({ useHostsStore: () => state }))
vi.mock("@/utils/i18n", () => ({ useI18n: () => ({ t: (key) => key }) }))

import CodexLoginModal from "./CodexLoginModal.vue"

async function loginRequest(activeHost) {
  state.activeHost = activeHost
  const fetchMock = vi.fn().mockResolvedValue({ ok: false, status: 401, text: async () => "" })
  vi.stubGlobal("fetch", fetchMock)
  const wrapper = mount(CodexLoginModal, { props: { open: false }, shallow: true })
  await wrapper.setProps({ open: true })
  await flushPromises()
  wrapper.unmount()
  expect(fetchMock).toHaveBeenCalledTimes(1)
  return fetchMock.mock.calls[0]
}

describe("CodexLoginModal request", () => {
  afterEach(() => vi.unstubAllGlobals())

  it("sends each credential of a remote host in its own header", async () => {
    const [url, options] = await loginRequest({
      url: "http://kt.lan:8001",
      token: "HOST",
      adminToken: "ADMIN",
      userToken: "USER",
    })
    expect(url).toBe("http://kt.lan:8001/api/settings/codex-login-stream")
    expect(options.headers).toMatchObject({
      "X-KT-Host-Token": "HOST",
      "X-Admin-Token": "ADMIN",
      Authorization: "Bearer USER",
    })
  })

  it("sends no credentials to its own origin", async () => {
    const [url, options] = await loginRequest(null)
    expect(url).toBe("/api/settings/codex-login-stream")
    expect(options.headers).toEqual({ "Content-Type": "application/json" })
  })
})
