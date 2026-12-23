import { flushPromises } from "@vue/test-utils"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

const { hosts, auth, startFileDrag } = vi.hoisted(() => ({
  hosts: { activeHostId: null },
  auth: { sameOriginUser: null },
  startFileDrag: vi.fn(),
}))
vi.mock("@/platform/hosts/hosts", () => ({ useHostsStore: () => hosts }))
vi.mock("@/platform/hosts/auth", () => ({ useAuthStore: () => auth }))
vi.mock("@/platform/desktop/hostBridge", () => ({
  fileDragOutSupported: () => true,
  startFileDrag,
}))

import { dragToolImageOut } from "./toolImageDrag.js"

const url = "/api/sessions/local/artifacts/generated_images/cat.png"
const response = (path) => ({ ok: true, json: async () => ({ path }) })
let sequence = 0
let currentUrl
const drag = () => {
  const event = new Event("dragstart", { cancelable: true })
  dragToolImageOut(event, currentUrl)
  return event
}

beforeEach(() => {
  currentUrl = url.replace("/local/", `/local-${sequence++}/`)
  hosts.activeHostId = null
  auth.sameOriginUser = null
  startFileDrag.mockReset()
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => response("/local/cat.png")),
  )
})
afterEach(() => vi.unstubAllGlobals())

describe("local tool image drag", () => {
  it("leaves remote-host drags to the browser without resolving a local namesake", async () => {
    hosts.activeHostId = "remote"
    expect(drag().defaultPrevented).toBe(false)
    await flushPromises()
    expect(fetch).not.toHaveBeenCalled()
    expect(startFileDrag).not.toHaveBeenCalled()
  })

  it("resolves every drag anew rather than caching paths across sessions", async () => {
    drag()
    await flushPromises()
    fetch.mockResolvedValueOnce(response("/other-user/cat.png"))
    drag()
    await flushPromises()
    expect(fetch).toHaveBeenCalledTimes(2)
    expect(startFileDrag).toHaveBeenLastCalledWith(["/other-user/cat.png"])
  })

  it.each(["host", "user"])("discards a response after the %s changes", async (changed) => {
    let finish
    fetch.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          finish = resolve
        }),
    )
    drag()
    if (changed === "host") hosts.activeHostId = "remote"
    else auth.sameOriginUser = { id: 2 }
    finish(response("/local/cat.png"))
    await flushPromises()
    expect(startFileDrag).not.toHaveBeenCalled()
  })

  it.each(["pointerup", "mouseup", "pointercancel", "blur", "mousedown"])(
    "discards a delayed lookup after %s",
    async (type) => {
      let finish
      fetch.mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            finish = resolve
          }),
      )
      drag()
      window.dispatchEvent(new Event(type))
      finish(response("/old/cat.png"))
      await flushPromises()
      expect(startFileDrag).not.toHaveBeenCalled()
    },
  )

  it("only starts the latest drag when lookups finish out of order", async () => {
    let finish
    fetch.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          finish = resolve
        }),
    )
    drag()
    drag()
    await flushPromises()
    finish(response("/old/cat.png"))
    await flushPromises()
    expect(startFileDrag).toHaveBeenCalledTimes(1)
    expect(startFileDrag).toHaveBeenCalledWith(["/local/cat.png"])
  })

  it.each([null, {}, 42, ""])("ignores malformed path %j", async (path) => {
    fetch.mockResolvedValueOnce(response(path))
    drag()
    await flushPromises()
    expect(startFileDrag).not.toHaveBeenCalled()
  })

  it("ignores lookup failures and retries on the next drag", async () => {
    fetch.mockRejectedValueOnce(new Error("offline"))
    drag()
    await flushPromises()
    expect(startFileDrag).not.toHaveBeenCalled()
    drag()
    await flushPromises()
    expect(startFileDrag).toHaveBeenCalledWith(["/local/cat.png"])
  })
})
