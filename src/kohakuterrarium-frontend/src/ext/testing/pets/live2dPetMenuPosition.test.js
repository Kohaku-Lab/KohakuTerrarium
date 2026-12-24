import { afterEach, expect, it, vi } from "vitest"
import { connectMenuPosition } from "../../../../../../examples/packages/live2d_pet/ui/menu-position.js"

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
  vi.useRealTimers()
  history.replaceState(null, "", "/")
  document.body.replaceChildren()
})

it("waits for its current host viewport, ignores stale replies, and cancels on close", async () => {
  vi.useFakeTimers()
  history.replaceState(null, "", "/stage.html?mini=1&channel=menu")
  vi.spyOn(document, "referrer", "get").mockReturnValue("http://localhost/")
  const host = { postMessage: vi.fn() }
  vi.stubGlobal("parent", host)
  const menu = document.createElement("section")
  menu.style.visibility = "hidden"
  const position = connectMenuPosition(menu)
  const reply = (request, source = host, channel = "menu") =>
    window.dispatchEvent(
      new MessageEvent("message", {
        source,
        origin: "http://localhost",
        data: {
          type: "kt-live2d-menu-viewport",
          channel,
          request,
          viewport: [200, 100, 320, 500],
        },
      }),
    )
  try {
    const first = position.position(300, 400)
    const old = host.postMessage.mock.lastCall[0].request
    const second = position.position(250, 150)
    const current = host.postMessage.mock.lastCall[0].request
    reply(old)
    reply(current, null)
    reply(current, host, "stale")
    await Promise.resolve()
    expect(menu.style.visibility).toBe("hidden")
    reply(current)
    await Promise.all([first, second])
    expect(menu.style.left).toBe("250px")
    expect(menu.style.top).toBe("150px")
    expect(menu.style.maxHeight).toBe("488px")
    expect(menu.style.visibility).toBe("")
    const cancelled = position.position(0, 0)
    position.cancel()
    menu.hidden = true
    reply(host.postMessage.mock.lastCall[0].request)
    await cancelled
    expect(menu.style.left).toBe("250px")
    menu.hidden = false
    const fallback = position.position(10, 20)
    await vi.advanceTimersByTimeAsync(500)
    await fallback
    expect(menu.style.left).toBe("10px")
    position.dispose()
    const count = host.postMessage.mock.calls.length
    window.dispatchEvent(new Event("resize"))
    expect(host.postMessage).toHaveBeenCalledTimes(count)
  } finally {
    position.dispose()
  }
})
