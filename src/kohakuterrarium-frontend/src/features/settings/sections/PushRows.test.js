import { flushPromises, mount } from "@vue/test-utils"
import ElementPlus from "element-plus"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/platform/api/api", () => ({ default: { request: vi.fn() } }))
vi.mock("@/features/attention/store/noticeWorker", () => ({ readyNotices: async () => null }))

import api from "@/platform/api/api"
import { keepPush } from "@/features/attention/push/kept"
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
  delete window.KohakuBridge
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

  it("leaves it to the row above in the app of a phone, and lists the other devices", async () => {
    browser({ PushManager: null })
    window.KohakuBridge = { place: () => "{}" }
    const page = mounted()
    await flushPromises()
    expect(page.find("[data-push-row]").exists()).toBe(false)
    expect(page.find("[data-push-device]").text()).toContain("Pixel")
  })

  /** The app of a phone as the page sees it; `asked` is what the page wanted of it. */
  function phone(notices, registered) {
    const asked = []
    const hand = (what, json) => {
      asked.push([what, JSON.parse(json)])
      if (what === "noticesOn")
        queueMicrotask(() =>
          window.dispatchEvent(
            new CustomEvent("kt-hand", { detail: { what: "registered", detail: registered } }),
          ),
        )
      return JSON.stringify(what === "can" ? { notices } : {})
    }
    window.KohakuBridge = { place: () => "{}", hand }
    return asked
  }

  it("leads to the settings of Android once the user has refused there", async () => {
    browser({ PushManager: null })
    phone("denied")
    const page = mounted()
    await flushPromises()
    await page.find("[data-push-allow]").trigger("click")
    expect(page.props("allow")).toHaveBeenCalled()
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

  it("is on before the server has answered, and a tap switches off what the worker renewed", async () => {
    browser()
    keepPush({ id: "old", works: true })
    const renewed = { body: { was: "new" } }
    const cache = { match: async () => ({ json: async () => renewed }), delete: vi.fn() }
    vi.stubGlobal("caches", { open: async () => cache })
    let answer
    api.request.mockReturnValueOnce(new Promise((resolve) => (answer = resolve)))
    const page = mounted()
    await page.vm.$nextTick()
    const button = page.find("[data-push-switch]")
    expect(button.classes()).toContain("is-checked")
    await button.trigger("click")
    await flushPromises()
    const asked = api.request.mock.calls.map(([call]) => `${call.method} ${call.url}`)
    expect(asked).toContain("delete /push/devices/new")
    expect(asked.filter((call) => call.startsWith("put"))).toEqual([])
    answer({ data: { key: "k", devices: [], off: [] } })
  })

  it("has none for a page of another KT", async () => {
    browser()
    useHostsStore().activeHostId = "elsewhere"
    const page = mounted()
    await flushPromises()
    expect(page.find("[data-push-switch]").exists()).toBe(false)
  })

  // Last: from here on the page keeps it renewed.
  it("switches the app of a phone on with the address it has, also without https", async () => {
    browser({ isSecureContext: false, PushManager: null })
    const given = { endpoint: "https://fcm.example/1", keys: { p256dh: "p", auth: "a" } }
    const asked = phone("granted", given)
    const page = mounted()
    await flushPromises()
    await page.find("[data-push-switch]").trigger("click")
    await vi.waitFor(() =>
      expect(api.request.mock.calls.some(([one]) => one.method === "put")).toBe(true),
    )
    const [{ data }] = api.request.mock.calls.find(([one]) => one.method === "put")
    expect(data).toMatchObject({ ...given, answers: true, works: true, preview: true })
    expect(asked).toContainEqual(["noticesOn", { key: "k" }])
  })
})
