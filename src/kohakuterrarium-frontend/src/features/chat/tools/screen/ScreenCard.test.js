import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { defineComponent, h } from "vue"

const sockets = vi.hoisted(() => [])
vi.mock("@/platform/ws/wsUrl", () => ({
  openSocket: (path) => {
    const socket = { path, readyState: 1, sent: [], send: (m) => socket.sent.push(JSON.parse(m)) }
    socket.close = () => (socket.closed = true)
    sockets.push(socket)
    return socket
  },
}))

import ScreenCard from "./ScreenCard.vue"
import { provideScreenLink, screenCards } from "./screenLink.js"

let wrapper
let drawn
const open = vi.fn()
const PICTURE = "/api/sessions/s1/artifacts/screens/a.jpg"

function card(props) {
  const Host = defineComponent({
    props: { kept: { type: Object, default: null } },
    setup(host) {
      provideScreenLink({
        open,
        pathOf: (place) => `/ws/${place}`,
        named: (place) => place,
      })
      return () => h(ScreenCard, { place: "browser", kept: host.kept })
    },
  })
  wrapper = mount(Host, { props })
}
const tell = async (message) => {
  sockets.at(-1).onmessage({ data: message instanceof Blob ? message : JSON.stringify(message) })
  await vi.advanceTimersByTimeAsync(0)
}
const state = (more) => ({ type: "state", running: true, size: [1280, 800], ...more })
const shown = (part) =>
  wrapper.find(part).exists() && wrapper.find(part).element.style.display !== "none"

beforeEach(() => {
  vi.useFakeTimers()
  setActivePinia(createPinia())
  sockets.length = 0
  open.mockClear()
  drawn = 0
  vi.stubGlobal("createImageBitmap", async () => ({ width: 358, height: 224, close() {} }))
  vi.stubGlobal("requestAnimationFrame", (then) => setTimeout(then, 16))
  HTMLCanvasElement.prototype.getContext = () => ({ drawImage: () => drawn++ })
})
afterEach(() => {
  wrapper?.unmount()
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

describe("the card of a screen", () => {
  it("shows what goes on, about one small picture a second, and keeps the last one", async () => {
    card()
    const room = () => wrapper.find(".chat-card-picture").exists()
    await tell({ type: "places", place: "browser", places: ["browser"] })
    // no room for a picture while the browser does not run, as before the user allowed the call
    await tell(state({ running: false }))
    expect(room()).toBe(false)
    const opening = { kind: "open", target: "https://shop.test/cart" }
    const url = "https://shop.test/cart"
    await tell(state({ private: false, title: "Shop", url, doing: true, step: opening }))
    expect(room()).toBe(true)
    expect(wrapper.text().match(/shop\.test/g)).toHaveLength(1)
    const step = { kind: "click", target: "Send" }
    await tell(
      state({ private: false, title: "Shop", url: "https://shop.test/cart", doing: true, step }),
    )
    const [socket] = sockets
    expect(socket.sent.at(-1)).toEqual({ type: "view", fit: [358, 224], card: true })
    expect(wrapper.text()).toContain("Shop")
    expect(wrapper.text()).toContain("clicks “Send” · shop.test/cart")

    let came = 0
    const asked = () => socket.sent.filter((one) => one.type === "shown").length
    for (let ms = 0; ms < 10_000; ms += 50) {
      if (came - asked() < 2) {
        came += 1
        await tell(new Blob(["jpeg"]))
      }
      await vi.advanceTimersByTimeAsync(50)
    }
    expect(came).toBeGreaterThanOrEqual(9)
    expect(came).toBeLessThanOrEqual(12)
    await wrapper.get("[data-testid=screen-card]").trigger("click")
    expect(open).toHaveBeenLastCalledWith("browser", null, undefined)

    await wrapper.setProps({ kept: { picture: PICTURE, title: "Shop", url: "" } })
    expect(socket.closed).toBe(true)
    expect(shown("canvas")).toBe(true)
    await wrapper.get("img").trigger("load")
    expect([shown("canvas"), shown("img")]).toEqual([false, true])
    await wrapper.get("[data-testid=screen-card]").trigger("click")
    expect(open).toHaveBeenLastCalledWith("browser", PICTURE, undefined)
  })

  it("draws nothing until the server says that it is not private", async () => {
    card()
    await tell({ type: "places", place: "browser", places: ["browser"] })
    await tell(state())
    await tell(new Blob(["jpeg"]))
    await vi.advanceTimersByTimeAsync(100)
    expect([drawn, shown("canvas")]).toEqual([0, false])
    await tell(state({ private: false }))
    expect([drawn, shown("canvas")]).toEqual([1, true])
    await tell(state({ private: true }))
    expect(shown("canvas")).toBe(false)
  })
})

describe("where the cards of a turn stand", () => {
  const call = (id, name, more = {}) => ({ type: "tool", id, jobId: id, name, args: {}, ...more })
  const named = (place) => place || "linux.docker"
  const kept = { place: "browser", picture: "screens/a.jpg" }
  const user = { role: "user" }

  it.each([
    [
      "one at the first call while it runs",
      [[user], [call("a", "browser_open"), call("b", "browser_act")]],
      true,
      ["a:live"],
    ],
    [
      "one for each screen",
      [
        [user],
        [
          call("a", "computer_do"),
          call("b", "browser_act"),
          call("c", "computer_look", { args: { place: "linux.docker" } }),
        ],
      ],
      true,
      ["a:live", "b:live"],
    ],
    [
      "none again in a later answer of the turn",
      [[user], [call("a", "browser_open")], [call("b", "browser_act")]],
      true,
      [],
    ],
    [
      "one again in the next turn",
      [[user], [call("a", "browser_open")], [user], [call("b", "browser_act")]],
      true,
      ["b:live"],
    ],
    [
      "none of a turn from before there were cards",
      [[user], [call("a", "browser_open")]],
      false,
      [],
    ],
    [
      "what was kept",
      [[user], [call("a", "browser_open", { screen: kept }), call("b", "browser_act")]],
      false,
      ["a:kept"],
    ],
    ["none for a sub-agent", [[user], [call("a", "browser_open", { kind: "subagent" })]], true, []],
  ])("%s", (_, turns, running, wanted) => {
    const rows = turns.map((parts) =>
      parts[0] === user ? { ...user } : { role: "assistant", parts },
    )
    const cards = screenCards(rows, rows.at(-1), { running, named })
    expect(cards.map((one) => `${one.id}:${one.kept ? "kept" : "live"}`)).toEqual(wanted)
  })
})
