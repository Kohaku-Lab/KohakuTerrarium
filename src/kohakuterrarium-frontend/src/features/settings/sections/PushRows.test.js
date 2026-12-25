import { flushPromises, mount } from "@vue/test-utils"
import ElementPlus from "element-plus"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/platform/api/api", () => ({ default: { request: vi.fn() } }))

import api from "@/platform/api/api"
import { useHostsStore } from "@/platform/hosts/hosts"

import PushRows from "./PushRows.vue"

const mounted = () =>
  mount(PushRows, { props: { allow: vi.fn() }, global: { plugins: [ElementPlus] } })

/** A browser that can have them; `lacks` takes something of it away. */
function browser(lacks = {}) {
  vi.stubGlobal("isSecureContext", lacks.isSecureContext ?? true)
  vi.stubGlobal("PushManager", "PushManager" in lacks ? undefined : class {})
  vi.stubGlobal("Notification", { permission: lacks.permission || "default" })
  Object.defineProperty(navigator, "serviceWorker", { configurable: true, value: {} })
  Object.defineProperty(navigator, "standalone", { configurable: true, value: lacks.standalone })
}

beforeEach(() => {
  localStorage.clear()
  setActivePinia(createPinia())
  api.request.mockResolvedValue({
    data: { key: "k", devices: [{ id: "a", name: "Pixel", trouble: "HTTP 503" }], off: [] },
  })
})

afterEach(() => {
  vi.unstubAllGlobals()
  delete navigator.standalone
  delete navigator.serviceWorker
})

describe("PushRows", () => {
  it.each([
    ["an address without https", { isSecureContext: false }, /https/],
    ["Safari on an iPhone", { standalone: false, PushManager: null }, /home screen/i],
    ["a browser without push", { PushManager: null }, /this browser/i],
    ["blocked notifications", { permission: "denied" }, /blocked/i],
  ])("says why this device cannot have them: %s", async (_name, lacks, words) => {
    browser(lacks)
    const page = mounted()
    await flushPromises()
    expect(page.find("[data-push-switch]").exists()).toBe(false)
    expect(page.find("[data-push-row]").text()).toMatch(words)
    // Only where another address helps is there a way to it.
    expect(page.find("[data-push-remote]").exists()).toBe(lacks.isSecureContext === false)
  })

  it("lists the other devices with their trouble and switches one off", async () => {
    browser()
    const page = mounted()
    await flushPromises()
    expect(page.find("[data-push-switch]").exists()).toBe(true)
    const row = page.find("[data-push-device]")
    expect(row.text()).toContain("Pixel")
    expect(row.text()).toContain("HTTP 503")
    await row.find("button").trigger("click")
    await flushPromises()
    const asked = api.request.mock.calls.map(([call]) => `${call.method} ${call.url}`)
    expect(asked).toContain("delete /push/devices/a")
  })

  it("has none for a page of another KT", async () => {
    browser()
    useHostsStore().activeHostId = "elsewhere"
    const page = mounted()
    await flushPromises()
    expect(page.find("[data-push-switch]").exists()).toBe(false)
  })
})
