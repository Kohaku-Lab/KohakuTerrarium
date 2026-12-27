import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, describe, expect, it, vi } from "vitest"

const state = vi.hoisted(() => ({
  activeHost: null,
  get loginHost() {
    return this.activeHost
  },
}))
vi.mock("@/platform/hosts/hosts", () => ({ useHostsStore: () => state }))
vi.mock("@/platform/i18n/i18n", () => ({
  useI18n: () => ({ t: (key, values) => (values ? `${key} ${JSON.stringify(values)}` : key) }),
}))
vi.mock("@/platform/links/openLinks", () => ({ openExternal: vi.fn() }))

import { openExternal } from "@/platform/links/openLinks"
import { connecting, leaveConnecting } from "@/state/setup/state"
import CodexLoginModal from "./CodexLoginModal.vue"

const Dialog = { template: "<div><slot /><slot name='footer' /></div>" }
const Button = { template: "<button><slot /></button>" }

/** Every request gets the next of `streams`: lines that arrive, then the end or silence. */
function server(...streams) {
  const signals = []
  const fetchMock = vi.fn(async (_url, { signal }) => {
    signals.push(signal)
    const { lines, open } = streams.shift()
    const body = new ReadableStream({
      start(controller) {
        const text = lines.map((line) => `${JSON.stringify(line)}\n`).join("")
        // Cut in the middle of a line, as a network does.
        for (const part of [text.slice(0, 9), text.slice(9)]) {
          controller.enqueue(new TextEncoder().encode(part))
        }
        if (!open) controller.close()
      },
    })
    return { ok: true, body }
  })
  vi.stubGlobal("fetch", fetchMock)
  return { signals, ways: () => fetchMock.mock.calls.map(([url]) => url) }
}

async function open(props = {}, host = null) {
  setActivePinia(createPinia())
  state.activeHost = host
  const wrapper = mount(CodexLoginModal, {
    props: { open: true, ...props },
    global: { stubs: { "el-dialog": Dialog, "el-button": Button } },
  })
  await flushPromises()
  return wrapper
}

const PAGE = { event: "browser_url", url: "https://auth.example/authorize" }
const CODE = {
  event: "device_code",
  verification_url: "https://auth.example/device",
  user_code: "ABCD-1234",
  expires_in: 900,
}
const at = (wrapper, name) => wrapper.find(`[data-test="${name}"]`)

afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
  openExternal.mockClear()
})

describe("CodexLoginModal", () => {
  it("shows the page beside KT, and a code on request", async () => {
    const { signals, ways } = server({ lines: [PAGE], open: true }, { lines: [CODE], open: true })
    const modal = await open()
    expect(at(modal, "setup-sign-in-code").exists()).toBe(false)
    expect(at(modal, "setup-code-warning").exists()).toBe(false)
    await at(modal, "setup-open-page").trigger("click")
    expect(openExternal).toHaveBeenCalledWith(PAGE.url)

    await at(modal, "setup-by-code").trigger("click")
    await flushPromises()
    expect(signals[0].aborted).toBe(true)
    expect(at(modal, "setup-sign-in-code").text()).toBe("ABCD-1234")
    expect(at(modal, "setup-by-code").exists()).toBe(false)
    expect(at(modal, "setup-code-warning").text()).toBe("setup.signIn.codeWarning")
    expect(modal.text()).toContain('"minutes":15')
    expect(ways()).toEqual([
      "/api/settings/codex-login-stream?way=browser",
      "/api/settings/codex-login-stream?way=code",
    ])
    modal.unmount()
    expect(signals[1].aborted).toBe(true)
  })

  it.each([
    [
      {},
      { url: "http://kt.lan:8001" },
      "http://kt.lan:8001/api/settings/codex-login-stream?way=code",
    ],
    [{ node: "w1" }, null, "/api/settings/codex-login-stream?way=code&node=w1"],
  ])("goes by code where the page cannot come back: %o", async (props, host, url) => {
    const { ways } = server({ lines: [CODE], open: true })
    const modal = await open(props, host)
    expect(ways()).toEqual([url])
    modal.unmount()
  })

  it("closes once signed in", async () => {
    vi.useFakeTimers()
    server({ lines: [PAGE, { event: "ping" }, { event: "completed", expires_at: 5 }] })
    const modal = await open()
    expect(modal.emitted("done")).toEqual([[{ expiresAt: 5 }]])
    expect(modal.text()).toContain("codexLogin.success")
    vi.advanceTimersByTime(1300)
    expect(modal.emitted("close")).toHaveLength(1)
    modal.unmount()
  })

  it("stays open when it was opened again right after a success", async () => {
    vi.useFakeTimers()
    server({ lines: [{ event: "completed", expires_at: 5 }] }, { lines: [CODE], open: true })
    const modal = await open({ node: "w1" })
    await modal.setProps({ open: false })
    await modal.setProps({ open: true })
    await flushPromises()
    vi.advanceTimersByTime(1300)
    expect(modal.emitted("close")).toBeUndefined()
    expect(at(modal, "setup-sign-in-code").exists()).toBe(true)
    modal.unmount()
  })

  it("says why it failed, also when the server falls silent, and tries again", async () => {
    server(
      { lines: [PAGE, { event: "error", message: "ChatGPT did not allow it." }] },
      { lines: [PAGE] },
      { lines: [PAGE], open: true },
    )
    const modal = await open()
    expect(modal.text()).toContain("ChatGPT did not allow it.")
    await modal.find("button").trigger("click")
    await flushPromises()
    expect(modal.text()).toContain("setup.unreachable")
    await modal.find("button").trigger("click")
    await flushPromises()
    expect(at(modal, "setup-open-page").exists()).toBe(true)
    modal.unmount()
  })

  it("leads from a failure to every other way to connect a model", async () => {
    const failed = { event: "error", message: "Codex is not enabled for this workspace." }
    server({ lines: [failed] }, { lines: [failed] })
    const modal = await open()
    await at(modal, "codex-other-way").trigger("click")
    expect(modal.emitted("close")).toHaveLength(1)
    expect(connecting.value).toBe(true)
    leaveConnecting()
    // The ways of the setup page are those of the host, not of a worker.
    const worker = await open({ node: "w1" })
    expect(at(worker, "codex-other-way").exists()).toBe(false)
  })

  it("sends each credential of a remote host in its own header, and none to its own", async () => {
    const asked = []
    vi.stubGlobal("fetch", async (_url, options) => {
      asked.push(options.headers)
      return { ok: false, status: 401, text: async () => "" }
    })
    const host = {
      url: "http://kt.lan:8001",
      token: "HOST",
      adminToken: "ADMIN",
      userToken: "USER",
    }
    ;(await open({}, host)).unmount()
    ;(await open()).unmount()
    expect(asked[0]).toMatchObject({
      "X-KT-Host-Token": "HOST",
      "X-Admin-Token": "ADMIN",
      Authorization: "Bearer USER",
    })
    expect(asked[1]).toEqual({ "Content-Type": "application/json" })
  })
})
