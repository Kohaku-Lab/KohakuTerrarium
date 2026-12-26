import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/platform/api/api", () => ({
  default: { get: vi.fn() },
  settingsAPI: { getUIPrefs: vi.fn(), updateUIPrefs: vi.fn() },
}))

import api, { settingsAPI } from "@/platform/api/api"

import AppFrame from "./AppFrame.vue"

const host = () => ({ send: vi.fn(), setState: vi.fn() })
const widget = (spec, extra = {}) => ({
  id: "w_1",
  renderer: "kt.app",
  title: "Planner",
  spec,
  state: {},
  surface: "chat",
  ...extra,
})

beforeEach(() => {
  setActivePinia(createPinia())
  api.get.mockReset()
  settingsAPI.getUIPrefs.mockReset().mockResolvedValue({ values: {} })
  settingsAPI.updateUIPrefs.mockReset()
})

describe("AppFrame", () => {
  it("runs an inline document in a sandbox without an origin, with the CSP first", async () => {
    const w = mount(AppFrame, {
      props: {
        widget: widget({
          html: "<h1>Hi</h1>",
          allowed_hosts: ["esm.sh", "bad host"],
          data: { n: 1 },
        }),
        host: host(),
      },
    })
    await flushPromises()
    const frame = w.find('[data-test="app-frame-iframe"]')
    expect(frame.attributes("sandbox")).toBe("allow-scripts allow-forms allow-downloads")
    const srcdoc = frame.attributes("srcdoc")
    expect(srcdoc.startsWith('<meta http-equiv="Content-Security-Policy"')).toBe(true)
    expect(srcdoc).toContain("https://esm.sh")
    expect(srcdoc).not.toContain("bad host")
    expect(srcdoc).toContain('"data":{"n":1}')
    expect(srcdoc.endsWith("<h1>Hi</h1>")).toBe(true)
  })

  it("says when what the user pressed in the page can be sent", async () => {
    const away = { ...host(), send: vi.fn(() => false), awayAt: "desk" }
    const w = mount(AppFrame, {
      props: { widget: widget({ html: "<button>Go</button>" }), host: away },
      attachTo: document.body,
    })
    await flushPromises()
    expect(w.text()).not.toContain("once desk is back")
    const frame = w.get('[data-test="app-frame-iframe"]')
    await frame.trigger("focus")
    const data = { jsonrpc: "2.0", id: 1, method: "kt/send", params: { name: "go" } }
    window.dispatchEvent(new MessageEvent("message", { data, source: frame.element.contentWindow }))
    await flushPromises()
    expect(away.send).toHaveBeenCalledTimes(1)
    expect(w.text()).toContain("can be used once desk is back")
    w.unmount()
  })

  it("saves a file of KT from the app of a phone only when the user pressed in the page", async () => {
    const saved = []
    window.KohakuBridge = { place: () => "{}" }
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function () {
      saved.push(this.getAttribute("href"))
    })
    const w = mount(AppFrame, {
      props: { widget: widget({ html: "<p>Tea</p>" }), host: host() },
      attachTo: document.body,
    })
    try {
      await flushPromises()
      const frame = w.get('[data-test="app-frame-iframe"]')
      // The browser view of the app would save what the frame leads itself to.
      expect(frame.attributes("sandbox")).toBe("allow-scripts allow-forms")
      const url = `${window.location.origin}/api/sessions/s/viewer/export`
      const data = { jsonrpc: "2.0", method: "kt/openLink", params: { url } }
      const ask = () =>
        window.dispatchEvent(
          new MessageEvent("message", { data, source: frame.element.contentWindow }),
        )
      ask()
      expect(saved).toEqual([])
      await frame.trigger("focus")
      ask()
      expect(saved).toEqual([url])
    } finally {
      w.unmount()
      click.mockRestore()
      delete window.KohakuBridge
    }
  })

  it("loads a stored document through the API client", async () => {
    api.get.mockResolvedValue({ data: "<p>stored</p>" })
    const w = mount(AppFrame, {
      props: {
        widget: widget({
          document_url: "/api/sessions/run/artifacts/apps/docs/abc.html",
          sha256: "abc",
        }),
        host: host(),
      },
    })
    await flushPromises()
    expect(api.get).toHaveBeenCalledWith(
      "/sessions/run/artifacts/apps/docs/abc.html",
      expect.objectContaining({ responseType: "text" }),
    )
    expect(w.find('[data-test="app-frame-iframe"]').attributes("srcdoc")).toContain("<p>stored</p>")
  })

  it("refuses a document URL outside session artifacts", async () => {
    const w = mount(AppFrame, {
      props: { widget: widget({ document_url: "https://evil.example/x.html" }), host: host() },
    })
    await flushPromises()
    expect(api.get).not.toHaveBeenCalled()
    expect(w.find('[data-test="app-frame-load-error"]').exists()).toBe(true)
  })

  it("a pinned HTML block runs without a bridge or allow-list", async () => {
    const w = mount(AppFrame, { props: { html: "<b>pinned</b>", title: "Pinned" } })
    await flushPromises()
    const srcdoc = w.find('[data-test="app-frame-iframe"]').attributes("srcdoc")
    expect(srcdoc).not.toContain("<script>")
    expect(srcdoc).not.toContain("https://")
  })

  it("shows sent messages and script errors from its own frame only", async () => {
    const pageErrors = { failed: vi.fn(), told: () => false }
    const h = { ...host(), pageErrors }
    const w = mount(AppFrame, {
      props: { widget: widget({ html: "<p>x</p>" }), host: h },
      attachTo: document.body,
    })
    await flushPromises()
    const frameEl = w.find("iframe").element
    const source = frameEl.contentWindow
    w.vm.bridge.noteInteraction()
    window.dispatchEvent(
      new MessageEvent("message", {
        source,
        data: { jsonrpc: "2.0", id: 1, method: "kt/send", params: { name: "done", data: {} } },
      }),
    )
    window.dispatchEvent(
      new MessageEvent("message", {
        source: window,
        data: { jsonrpc: "2.0", method: "kt/error", params: { message: "spoofed" } },
      }),
    )
    window.dispatchEvent(
      new MessageEvent("message", {
        source,
        data: { jsonrpc: "2.0", method: "kt/error", params: { message: "x is undefined" } },
      }),
    )
    await flushPromises()
    expect(h.send).toHaveBeenCalledWith("done", {}, "app")
    expect(w.find('[data-test="app-frame-error"]').text()).toContain("x is undefined")
    expect(w.text()).not.toContain("spoofed")

    // A failed request is for the creature; the page itself says that data is missing.
    const params = { message: "status 404", quiet: true }
    const data = { jsonrpc: "2.0", method: "kt/error", params }
    window.dispatchEvent(new MessageEvent("message", { source, data }))
    await flushPromises()
    const heard = pageErrors.failed.mock.calls.map(([{ message }]) => message)
    expect(heard).toEqual(["x is undefined", "status 404"])
    expect(w.text()).not.toContain("status 404")
    w.unmount()
  })

  it.each([
    ["app-frame-allow", { always: ["old.example"], pages: { w_1: ["tiles.example"] } }],
    ["app-frame-allow-always", { always: ["old.example", "tiles.example"], pages: {} }],
  ])("loads again with the hosts that the user allows by %s", async (button, kept) => {
    const known = { "kt.page.hosts": { always: ["old.example"] } }
    settingsAPI.getUIPrefs.mockResolvedValue({ values: known })
    const w = mount(AppFrame, {
      props: { widget: widget({ html: "<p>map</p>" }), host: host() },
      attachTo: document.body,
    })
    await flushPromises()
    const srcdoc = () => w.get("iframe").attributes("srcdoc")
    expect(srcdoc()).toContain("https://old.example")
    const blocked = async (params) => {
      const data = {
        jsonrpc: "2.0",
        method: "kt/error",
        params: { message: `no ${params.host}`, ...params },
      }
      const source = w.get("iframe").element.contentWindow
      window.dispatchEvent(new MessageEvent("message", { source, data }))
      await flushPromises()
    }
    await blocked({ host: "data.example", closed: true })
    await blocked({ host: "bad host'", closed: false })
    expect(w.find(`[data-test="${button}"]`).exists()).toBe(false)
    await blocked({ host: "tiles.example", closed: false })
    await w.get(`[data-test="${button}"]`).trigger("click")
    await flushPromises()
    expect(settingsAPI.updateUIPrefs).toHaveBeenCalledWith({ "kt.page.hosts": kept })
    expect(srcdoc()).toMatch(/connect-src[^;]* https:\/\/tiles\.example wss:/)
    expect(srcdoc()).not.toContain("https://data.example")
    expect(w.find('[data-test="app-frame-error"]').exists()).toBe(false)
    w.unmount()
  })

  it("asks the page for a place, and hears of one only while it asks", async () => {
    const w = mount(AppFrame, {
      props: { widget: widget({}), html: "<p>x</p>", bridge: true, pointable: true },
      attachTo: document.body,
    })
    await flushPromises()
    expect(w.find("iframe").attributes("srcdoc")).toContain("kt/pointed")
    const source = w.find("iframe").element.contentWindow
    const asked = vi.spyOn(source, "postMessage")
    const answer = async (params, from = source) => {
      const data = { jsonrpc: "2.0", method: "kt/pointed", params }
      window.dispatchEvent(new MessageEvent("message", { source: from, data }))
      await flushPromises()
    }
    await answer({ label: "too early" })
    await w.setProps({ pointing: true })
    expect(asked.mock.lastCall[0]).toMatchObject({ method: "kt/point", params: { on: true } })
    await answer({ label: "spoofed" }, window)
    await answer({ label: "a bar" })
    await answer({ cancelled: true })
    expect(w.emitted("pointed")).toEqual([[{ label: "a bar" }], [null]])
    await w.find("iframe").trigger("load")
    expect(asked.mock.lastCall[0].params).toEqual({ on: true })
    w.unmount()
  })

  it("puts nothing about places into a page nobody can point at", async () => {
    const w = mount(AppFrame, { props: { widget: widget({ html: "<p>x</p>" }), host: host() } })
    await flushPromises()
    expect(w.find("iframe").attributes("srcdoc")).not.toContain("kt/pointed")
  })

  it("takes the reported content height as is, so it can shrink and never creeps", async () => {
    const w = mount(AppFrame, {
      props: { widget: widget({ html: "<p>x</p>" }), host: host() },
      attachTo: document.body,
    })
    await flushPromises()
    const frameEl = w.find("iframe").element
    const resize = (height) =>
      window.dispatchEvent(
        new MessageEvent("message", {
          source: frameEl.contentWindow,
          data: { jsonrpc: "2.0", method: "kt/resize", params: { height } },
        }),
      )
    resize(400)
    await flushPromises()
    expect([frameEl.style.height, frameEl.style.maxHeight]).toEqual(["400px", "70vh"])
    resize(400)
    await flushPromises()
    expect([frameEl.style.height, frameEl.style.maxHeight]).toEqual(["400px", "70vh"])
    resize(150)
    await flushPromises()
    expect([frameEl.style.height, frameEl.style.maxHeight]).toEqual(["150px", "70vh"])
    w.unmount()
  })
})

describe("AppFrame full screen, toolbar and viewport", () => {
  let observers
  beforeEach(() => {
    observers = []
    globalThis.ResizeObserver = class {
      constructor(fn) {
        this.fn = fn
        observers.push(this)
      }
      observe() {}
      disconnect() {}
    }
  })

  async function mountApp(extra = {}) {
    const w = mount(AppFrame, {
      props: { widget: widget({ html: "<p>hi</p>" }), host: host(), ...extra },
      attachTo: document.body,
    })
    await flushPromises()
    const frameEl = w.find("iframe").element
    const posted = []
    Object.defineProperty(frameEl, "contentWindow", {
      value: { postMessage: (m) => posted.push(m) },
      configurable: true,
    })
    return { w, frameEl, posted }
  }

  function resizeStage(width, height) {
    for (const o of observers) o.fn([{ contentRect: { width, height } }])
  }

  it("enters native full screen on its own shell and keeps the same iframe", async () => {
    const { w, frameEl, posted } = await mountApp()
    const shell = w.find('[data-test="app-frame"]').element
    shell.requestFullscreen = vi.fn(async () => {
      Object.defineProperty(document, "fullscreenElement", { value: shell, configurable: true })
      document.dispatchEvent(new Event("fullscreenchange"))
    })
    document.exitFullscreen = vi.fn(async () => {
      Object.defineProperty(document, "fullscreenElement", { value: null, configurable: true })
      document.dispatchEvent(new Event("fullscreenchange"))
    })
    await w.find('[data-test="app-frame-fullscreen"]').trigger("click")
    await flushPromises()
    expect(shell.requestFullscreen).toHaveBeenCalled()
    expect(w.find("iframe").element).toBe(frameEl)
    expect(w.find('[data-test="app-frame-exit"]').exists()).toBe(true)
    expect(posted.at(-1)).toMatchObject({ method: "kt/viewport", params: { mode: "fullscreen" } })
    await w.find('[data-test="app-frame-exit"]').trigger("click")
    await flushPromises()
    expect(document.exitFullscreen).toHaveBeenCalled()
    expect(w.find("iframe").element).toBe(frameEl)
    expect(posted.at(-1)).toMatchObject({ method: "kt/viewport", params: { mode: "chat" } })
    w.unmount()
  })

  it("falls back to a full-window overlay that Esc leaves, without reloading", async () => {
    const { w, frameEl } = await mountApp()
    await w.find('[data-test="app-frame-fullscreen"]').trigger("click")
    await flushPromises()
    const shell = w.find('[data-test="app-frame"]')
    expect(shell.classes()).toContain("app-frame-max")
    expect(frameEl.style.height).toBe("100%")
    expect(w.find("iframe").element).toBe(frameEl)
    window.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }))
    await flushPromises()
    expect(w.find('[data-test="app-frame"]').classes()).not.toContain("app-frame-max")
    expect(w.find("iframe").element).toBe(frameEl)
    w.unmount()
  })

  it("reports the stage size and mode to the app", async () => {
    const { w, posted } = await mountApp()
    resizeStage(412.4, 300)
    await flushPromises()
    expect(posted.at(-1)).toEqual({
      jsonrpc: "2.0",
      method: "kt/viewport",
      params: { width: 412, height: 300, mode: "chat" },
    })
    const count = posted.length
    resizeStage(412, 300)
    await flushPromises()
    expect(posted.length).toBe(count)
    expect(w.find("iframe").attributes("srcdoc")).toContain(
      '"viewport":{"width":0,"height":0,"mode":"chat"}',
    )
    w.unmount()
  })

  it("reload builds a fresh iframe with the current state; the source is read-only text", async () => {
    const { w, frameEl } = await mountApp()
    await w.setProps({ widget: widget({ html: "<p>hi</p>" }, { state: { n: 3 } }) })
    await w.find('[data-test="app-frame-reload"]').trigger("click")
    await flushPromises()
    const fresh = w.find("iframe").element
    expect(fresh).not.toBe(frameEl)
    expect(fresh.getAttribute("srcdoc")).toContain('"state":{"n":3}')
    await w.find('[data-test="app-frame-source"]').trigger("click")
    await flushPromises()
    const pre = document.body.querySelector(".app-frame-source")
    expect(pre.textContent).toBe("<p>hi</p>")
    expect(pre.querySelector("p")).toBeNull()
    w.unmount()
  })

  it("opens the app in a tab inside the same sandbox, with no opener", async () => {
    const { w } = await mountApp()
    const blobs = []
    const createObjectURL = vi.spyOn(URL, "createObjectURL").mockImplementation((blob) => {
      blobs.push(blob)
      return "blob:tab"
    })
    vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {})
    const open = vi.spyOn(window, "open").mockImplementation(() => null)
    await w.find('[data-test="app-frame-tab"]').trigger("click")
    expect(open).toHaveBeenCalledWith("blob:tab", "_blank", "noopener")
    const page = await blobs[0].text()
    expect(page).toContain('sandbox="allow-scripts allow-forms allow-downloads"')
    expect(page).toContain("Content-Security-Policy")
    expect(page).toContain("&quot;mode&quot;:&quot;tab&quot;")
    expect(page).not.toContain("allow-same-origin")
    createObjectURL.mockRestore()
    open.mockRestore()
    w.unmount()
  })
})
