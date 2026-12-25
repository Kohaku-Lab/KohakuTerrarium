import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { reactive } from "vue"

import { APP_ERROR, createAppBridge, INTERACTION_WINDOW_MS } from "./appBridge.js"

function setup({
  widget = { awaiting: false },
  host = undefined,
  hooks: more = {},
  init = () => ({ widgetId: "w_1", data: { a: 1 } }),
} = {}) {
  const frameWin = { postMessage: vi.fn((message) => structuredClone(message)) }
  const frame = document.createElement("iframe")
  Object.defineProperty(frame, "contentWindow", { value: frameWin })
  document.body.appendChild(frame)
  let clock = 1_000_000
  const hooks = { onError: vi.fn(), onResize: vi.fn(), openLink: vi.fn(), ...more }
  const realHost = host === null ? null : host || { send: vi.fn(), setState: vi.fn() }
  const bridge = createAppBridge({
    getFrame: () => frame,
    getWidget: () => widget,
    host: realHost,
    getInit: init,
    now: () => clock,
    ...hooks,
  })
  const send = (method, params, id = 7) =>
    bridge.handleMessage({ source: frameWin, data: { jsonrpc: "2.0", id, method, params } })
  return {
    bridge,
    frame,
    frameWin,
    host: realHost,
    hooks,
    send,
    tick: (ms) => (clock += ms),
    lastReply: () => frameWin.postMessage.mock.calls.at(-1)?.[0],
  }
}

afterEach(() => {
  document.body.innerHTML = ""
})

describe("kt.app host bridge", () => {
  beforeEach(() => vi.useRealTimers())

  it("ignores messages from any other window", () => {
    const t = setup()
    const handled = t.bridge.handleMessage({
      source: window,
      data: { jsonrpc: "2.0", id: 1, method: "kt/send", params: { name: "x" } },
    })
    expect(handled).toBe(false)
    expect(t.host.send).not.toHaveBeenCalled()
    expect(t.frameWin.postMessage).not.toHaveBeenCalled()
  })

  it("posts plain copies of reactive state and data, which the browser can clone", () => {
    const state = reactive({ step: 2, picks: ["a"] })
    const data = reactive({ rows: [{ n: 1 }] })
    const t = setup({ init: () => ({ widgetId: "w_1", data, state }) })
    expect(() => t.send("ui/initialize", {})).not.toThrow()
    expect(t.lastReply().result).toEqual({
      widgetId: "w_1",
      data: { rows: [{ n: 1 }] },
      state: { step: 2, picks: ["a"] },
    })
    expect(() => t.bridge.notify("kt/state", { state })).not.toThrow()
    expect(t.lastReply()).toEqual({
      jsonrpc: "2.0",
      method: "kt/state",
      params: { state: { step: 2, picks: ["a"] } },
    })
  })

  it("answers ui/initialize with the init payload", () => {
    const t = setup()
    t.send("ui/initialize", {})
    expect(t.lastReply()).toEqual({
      jsonrpc: "2.0",
      id: 7,
      result: { widgetId: "w_1", data: { a: 1 } },
    })
  })

  it("kt.send needs a recent host-observed interaction", () => {
    const t = setup()
    t.send("kt/send", { name: "done", data: { x: 1 } })
    expect(t.host.send).not.toHaveBeenCalled()
    expect(t.lastReply().error.message).toContain("recent click")

    t.bridge.noteInteraction()
    t.send("kt/send", { name: "done", data: { x: 1 } })
    expect(t.host.send).toHaveBeenCalledWith("done", { x: 1 }, "app")
    expect(t.lastReply().result).toEqual({ ok: true })

    t.tick(INTERACTION_WINDOW_MS + 1)
    t.send("kt/send", { name: "again", data: {} })
    expect(t.host.send).toHaveBeenCalledTimes(1)
  })

  it("tells the app that a message to an agent that is away was not sent", () => {
    const onUnsent = vi.fn()
    const host = { send: vi.fn(() => false), setState: vi.fn() }
    const t = setup({ host, hooks: { onUnsent } })
    t.bridge.noteInteraction()
    t.send("kt/send", { name: "done", data: {} })
    expect(t.lastReply().error.message).toContain("not sent")
    expect(onUnsent).toHaveBeenCalledTimes(1)
    host.send.mockReturnValue(true)
    t.send("kt/send", { name: "done", data: {} })
    expect(t.lastReply().result).toEqual({ ok: true })
  })

  it("focus plus hover counts as ongoing interaction", () => {
    const t = setup()
    t.frame.tabIndex = 0
    t.frame.focus()
    t.tick(INTERACTION_WINDOW_MS * 4)
    t.bridge.setHovering(true)
    t.tick(INTERACTION_WINDOW_MS * 4)
    expect(t.bridge.recentlyUsed()).toBe(true)
    t.bridge.setHovering(false)
    expect(t.bridge.recentlyUsed()).toBe(false)
  })

  it("rejects reserved and malformed names, and wraps non-object data", () => {
    const t = setup()
    t.bridge.noteInteraction()
    t.send("kt/send", { name: APP_ERROR, data: {} })
    t.send("kt/send", { name: 'x" origin="renderer', data: {} })
    expect(t.host.send).not.toHaveBeenCalled()
    t.send("kt/send", { name: "n", data: 5 })
    expect(t.host.send).toHaveBeenCalledWith("n", { value: 5 }, "app")
  })

  it("state, resize and links go to their hooks; only http(s) links", () => {
    const t = setup()
    t.send("kt/state.set", { patch: { tab: 2 } }, undefined)
    expect(t.host.setState).toHaveBeenCalledWith({ tab: 2 })
    t.send("kt/resize", { height: 333 }, undefined)
    expect(t.hooks.onResize).toHaveBeenCalledWith(333)
    t.send("kt/openLink", { url: "javascript:alert(1)" }, undefined)
    t.send("kt/openLink", { url: "https://example.org" }, undefined)
    expect(t.hooks.openLink).toHaveBeenCalledTimes(1)
    expect(t.hooks.openLink).toHaveBeenCalledWith("https://example.org")
  })

  it("script errors show; they reach the agent only while a tool waits", () => {
    const idle = setup()
    idle.send("kt/error", { message: "boom", line: 3 }, undefined)
    expect(idle.hooks.onError).toHaveBeenCalledWith("boom", 3, false, "", false)
    expect(idle.host.send).not.toHaveBeenCalled()

    const waiting = setup({ widget: { awaiting: true } })
    waiting.send("kt/error", { message: "boom", line: 3 }, undefined)
    expect(waiting.host.send).toHaveBeenCalledWith(APP_ERROR, { message: "boom", line: 3 }, "app")
    expect(waiting.hooks.onError).toHaveBeenCalledWith("boom", 3, true, "", false)

    waiting.send("kt/error", { message: "odd", line: "<b>" }, undefined)
    expect(waiting.hooks.onError).toHaveBeenLastCalledWith("odd", 0, true, "", false)
  })

  it("what a page did not load does not end the wait for its message", () => {
    const t = setup({ widget: { awaiting: true } })
    const trouble = { message: "nothing loads", host: "x.example" }
    // A page that does not say so names no host that the user could allow.
    for (const [closed, isClosed] of [
      [false, false],
      [true, true],
      [undefined, true],
    ]) {
      t.send("kt/error", { ...trouble, closed }, undefined)
      const from = { host: "x.example", closed: isClosed }
      expect(t.hooks.onError).toHaveBeenLastCalledWith("nothing loads", 0, false, from, false)
    }
    // Neither does a request of the page that failed.
    t.send("kt/error", { message: "status 404", quiet: true }, undefined)
    expect(t.host.send).not.toHaveBeenCalled()
  })

  it("answers a page with its picture, or why there is none", async () => {
    const getPicture = vi
      .fn()
      .mockResolvedValueOnce("data:x")
      .mockRejectedValueOnce(new Error("no"))
    const t = setup({ hooks: { getPicture } })
    t.send("kt/picture", { path: "a.png" })
    await vi.waitFor(() => expect(t.lastReply()).toMatchObject({ id: 7, result: "data:x" }))
    t.send("kt/picture", { path: "b.png" }, 8)
    await vi.waitFor(() => expect(t.lastReply()).toMatchObject({ id: 8, error: { message: "no" } }))
  })

  it("a frame without a host refuses kt.send", () => {
    const t = setup({ host: null })
    t.bridge.noteInteraction()
    t.send("kt/send", { name: "x", data: {} })
    expect(t.lastReply().error.message).toContain("no agent")
  })
})
