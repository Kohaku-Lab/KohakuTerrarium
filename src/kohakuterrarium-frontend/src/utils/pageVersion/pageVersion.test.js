import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

// Built pages name several scripts; the shared ones keep their names.
const SHARED = "/assets/vue-vendor-Same.js"

const page = (script, { title = "KohakuTerrarium", root = "app" } = {}) =>
  `<!doctype html><html><head><title>${title}</title>` +
  `<script type="module" crossorigin src="${SHARED}"></script>` +
  `<script type="module" crossorigin src="${script}"></script></head>` +
  `<body><div id="${root}"></div></body></html>`

const OLD = "/assets/startup-Old_1-aa.js"
const NEW = "/assets/startup-New_2-bb.js"
const NEWER = "/assets/startup-Newer_3.js"

const html =
  (body, { status = 200, type = "text/html; charset=utf-8" } = {}) =>
  () =>
    Promise.resolve(new Response(body, { status, headers: { "content-type": type } }))

let version, answer
beforeEach(async () => {
  vi.resetModules()
  document.head.innerHTML = [SHARED, OLD]
    .map((src) => `<script type="module" src="${src}"></script>`)
    .join("")
  document.body.innerHTML = '<div id="app"></div>'
  answer = html(page(OLD))
  vi.stubGlobal(
    "fetch",
    vi.fn((...args) => answer(...args)),
  )
  version = await import("./pageVersion")
})
afterEach(() => {
  vi.unstubAllGlobals()
  document.head.innerHTML = ""
})

describe("another build on the server", () => {
  it("is told when index.html names another start script", async () => {
    answer = html(page(NEW))
    expect(await version.checkPageVersion()).toBe(true)
    expect(version.updateNotice.value).toBe(true)
  })

  it.each([
    ["the same build", html(page(OLD))],
    ["a server that is down", () => Promise.reject(new TypeError("Failed to fetch"))],
    ["a proxy's error page", html(page(NEW), { status: 502 })],
    ["another app's page", html(page(NEW, { title: "Sign in" }))],
    ["a login page", html("<html><title>KohakuTerrarium</title><form></form></html>")],
    ["a page without the app", html(page(NEW, { root: "login" }))],
    ["the dev server", html(page("/src/main.js").replace(SHARED, "/@vite/client"))],
    ["an answer that is no page", html(page(NEW), { type: "application/json" })],
  ])("is not told for %s", async (_name, reply) => {
    answer = reply
    expect(await version.checkPageVersion()).toBe(false)
    expect(version.updateNotice.value).toBe(false)
  })

  it("is never looked for by a page of the dev server", async () => {
    document.head.innerHTML = '<script type="module" src="/src/main.js"></script>'
    answer = html(page(NEW))
    expect(await version.checkPageVersion()).toBe(false)
    expect(fetch).not.toHaveBeenCalled()
  })

  it("stays known through an outage and goes when the old build is back", async () => {
    answer = html(page(NEW))
    await version.checkPageVersion()
    answer = () => Promise.reject(new TypeError("Failed to fetch"))
    await version.checkPageVersion()
    expect(version.updateNotice.value).toBe(true)
    answer = html(page(OLD))
    await version.checkPageVersion()
    expect(version.updateNotice.value).toBe(false)
  })
})

describe("Later", () => {
  beforeEach(async () => {
    answer = html(page(NEW))
    await version.checkPageVersion()
    version.dismissUpdate()
  })

  it("holds at the next reconnects with the same build", async () => {
    await version.checkPageVersion()
    await version.checkPageVersion()
    expect(version.updateNotice.value).toBe(false)
    expect(version.pageIsOld.value).toBe(true)
  })

  it("ends with the next different build", async () => {
    answer = html(page(NEWER))
    await version.checkPageVersion()
    expect(version.updateNotice.value).toBe(true)
  })

  it("ends with the next part that cannot load", async () => {
    expect(await version.partFailed()).toBe(true)
    expect(version.updateNotice.value).toBe(true)
  })
})

describe("when it looks", () => {
  it("asks when the server is back and when a part fails, until stopped", async () => {
    const stop = version.watchPageVersion()
    window.dispatchEvent(new Event(version.SERVER_BACK))
    await vi.waitFor(() => expect(fetch).toHaveBeenCalledTimes(1))
    await version.checkPageVersion()
    fetch.mockClear()
    window.dispatchEvent(new Event("vite:preloadError"))
    expect(fetch).toHaveBeenCalledTimes(1)
    stop()
    await version.checkPageVersion()
    fetch.mockClear()
    window.dispatchEvent(new Event(version.SERVER_BACK))
    expect(fetch).not.toHaveBeenCalled()
  })

  it("asks once for parts that fail together", async () => {
    await Promise.all([version.partFailed(), version.partFailed(), version.partFailed()])
    expect(fetch).toHaveBeenCalledTimes(1)
  })
})
