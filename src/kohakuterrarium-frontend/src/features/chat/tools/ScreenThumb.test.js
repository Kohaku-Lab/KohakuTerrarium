import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

const sockets = vi.hoisted(() => [])
vi.mock("@/platform/ws/wsUrl", () => ({
  openSocket: (path) => {
    const socket = { path, readyState: 1, sent: [], send: (m) => socket.sent.push(JSON.parse(m)) }
    socket.close = () => (socket.closed = true)
    sockets.push(socket)
    return socket
  },
}))

import ScreenThumb from "./ScreenThumb.vue"

beforeEach(() => {
  vi.useFakeTimers()
  setActivePinia(createPinia())
  sockets.length = 0
  vi.stubGlobal("createImageBitmap", async () => ({ width: 160, height: 100, close() {} }))
  vi.stubGlobal("requestAnimationFrame", (then) => setTimeout(then, 16))
  HTMLCanvasElement.prototype.getContext = () => ({ drawImage() {} })
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

it("asks for one small picture a second, and for none in a call that is over at once", async () => {
  mount(ScreenThumb, { props: { path: "/ws/a/screen" } }).unmount()
  await vi.advanceTimersByTimeAsync(3000)
  expect(sockets).toHaveLength(0)

  const wrapper = mount(ScreenThumb, { props: { path: "/ws/a/screen" } })
  await vi.advanceTimersByTimeAsync(1100)
  const [socket] = sockets
  const tell = (message) => socket.onmessage({ data: JSON.stringify(message) })
  tell({ type: "places", place: "browser", places: ["browser"] })
  tell({ type: "state", running: true, size: [1280, 800] })
  await vi.advanceTimersByTimeAsync(0)
  expect(socket.sent.at(-1)).toEqual({ type: "view", fit: [160, 100] })

  // A server sends while no more than two pictures are unanswered, here at every chance.
  let open = 0
  let came = 0
  const asked = () => socket.sent.filter((one) => one.type === "shown").length
  for (let ms = 0; ms < 10_000; ms += 50) {
    if (open - asked() < 2) {
      open += 1
      came += 1
      socket.onmessage({ data: new Blob(["jpeg"]) })
    }
    await vi.advanceTimersByTimeAsync(50)
  }
  expect(came).toBeGreaterThanOrEqual(9)
  expect(came).toBeLessThanOrEqual(12)
  await wrapper.get("[data-testid=screen-thumb]").trigger("click")
  expect(wrapper.emitted("open")).toHaveLength(1)
  // the large view shows it now
  await wrapper.setProps({ path: "" })
  expect(socket.closed).toBe(true)
})
