import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { defineComponent, h, nextTick, reactive, ref } from "vue"

const sockets = vi.hoisted(() => [])
vi.mock("@/platform/ws/wsUrl", () => ({
  openSocket: (path) => {
    const socket = { path, readyState: 1, sent: [], send: (m) => socket.sent.push(JSON.parse(m)) }
    socket.close = () => (socket.closed = true)
    sockets.push(socket)
    return socket
  },
}))
const settings = vi.hoisted(() => ({ openSettingsSection: vi.fn() }))
vi.mock("@/features/settings/store/settingsNav", () => settings)

import { useChatStore } from "@/features/chat/store/chat"
import { createSessionV2, provideSessionV2 } from "@/features/session/model/sessionContext"

import ScreenSide from "./ScreenSide.vue"

let wrapper
let session

function open(payload = {}, names = ["alice", "bob"]) {
  const Host = defineComponent({
    setup() {
      session = provideSessionV2(
        createSessionV2({
          instance: ref({ id: "g1", creatures: names.map((name) => ({ name })), channels: [] }),
          instanceId: ref("g1"),
          chat: reactive({ activeTab: "alice", _rootSourceName: "alice" }),
        }),
      )
      return () => h(ScreenSide, { payload })
    },
  })
  wrapper = mount(Host, { attachTo: document.body, global: { stubs: { ElSelect: true } } })
}

const socket = () => sockets.at(-1)
async function say(...messages) {
  for (const message of messages) socket().onmessage({ data: JSON.stringify(message) })
  await nextTick()
}
const state = (more = {}) => ({
  type: "state",
  place: "linux.docker",
  running: true,
  size: [1280, 800],
  holder: "creature",
  waiting: false,
  ...more,
})
const PLACES = { type: "places", place: "linux.docker", places: ["linux.docker"] }
const FRAME = { type: "frame", jpeg: "AAAA" }
const part = (name) => wrapper.find(name.startsWith("[") ? name : `[data-test='${name}']`)

beforeEach(() => {
  vi.useFakeTimers()
  vi.stubGlobal("matchMedia", () => ({
    matches: false,
    addEventListener() {},
    removeEventListener() {},
  }))
  setActivePinia(createPinia())
  sockets.length = 0
})
afterEach(() => {
  wrapper.unmount()
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

describe("ScreenSide", () => {
  it("shows the screen of the creature it was opened for, and starts a desktop only on request", async () => {
    open({ creature: "bob" })
    expect(socket().path).toBe("/ws/sessions/g1/creatures/bob/screen")
    await say(PLACES, state({ running: false, size: [] }))
    expect(part("screen-picture").exists()).toBe(false)
    expect(socket().sent).toEqual([])
    await part("[data-action='start']").trigger("click")
    expect(socket().sent).toEqual([{ type: "start" }])
    expect(part("screen-said").text()).toContain("starts")
    await say(state(), FRAME)
    expect(part("screen-picture").attributes("src")).toBe("data:image/jpeg;base64,AAAA")
    await say(state({ running: false }))
    expect(part("screen-picture").exists()).toBe(false)
  })

  it("sends mouse and keys only while the user has them", async () => {
    open()
    await say(PLACES, state(), FRAME)
    const picture = part("screen-picture")
    picture.element.getBoundingClientRect = () => ({ left: 0, top: 0, width: 640, height: 400 })
    await picture.trigger("pointerdown", { clientX: 10, clientY: 10, button: 0 })
    expect(socket().sent).toEqual([])
    await part("[data-action='take']").trigger("click")
    await say(state({ holder: "user", waiting: true }))
    expect(part("screen-held").text()).toContain("alice waits")
    await picture.trigger("pointerdown", { clientX: 10, clientY: 10, button: 0 })
    for (const clientX of [20, 30, 40])
      await picture.trigger("pointermove", { clientX, clientY: 10 })
    await picture.trigger("pointerup", { clientX: 50, clientY: 10, button: 0 })
    await part("screen-keys").trigger("keydown", { key: "s", ctrlKey: true })
    const [taken, ...inputs] = socket().sent
    expect(taken).toEqual({ type: "take" })
    // the moves between two sendings are one, and none is lost before the button comes up
    expect(inputs.map((one) => one.step)).toEqual([
      { do: "down", x: 20, y: 20, button: "left" },
      { do: "move", x: 80, y: 20 },
      { do: "up", x: 100, y: 20, button: "left" },
      { do: "key", keys: "ctrl+s" },
    ])
    await part("[data-action='give-back']").trigger("click")
    expect(socket().sent.at(-1)).toEqual({ type: "give_back" })
  })

  it("types what an input method or a paste gives, once", async () => {
    open()
    await say(PLACES, state({ holder: "user" }), FRAME)
    const keys = part("screen-keys")
    keys.element.value = "琥珀"
    await keys.trigger("input", { isComposing: true })
    await keys.trigger("compositionend")
    await keys.trigger("keydown", { key: "v", ctrlKey: true })
    await keys.trigger("paste", { clipboardData: { getData: () => "from here" } })
    expect(socket().sent.map((one) => one.step)).toEqual([
      { do: "type", text: "琥珀" },
      { do: "type", text: "from here" },
    ])
    expect(keys.element.value).toBe("")
  })

  it("says for a while that an input did not arrive", async () => {
    open()
    await say(PLACES, state({ holder: "user" }), FRAME, { type: "missed", sent: false })
    expect(part("screen-missed").text()).toContain("was not sent")
    vi.advanceTimersByTime(4000)
    await say({ type: "missed", sent: true })
    expect(part("screen-missed").text()).toContain("may not have arrived")
    vi.advanceTimersByTime(4000)
    await nextTick()
    expect(part("screen-missed").exists()).toBe(true)
    vi.advanceTimersByTime(2000)
    await nextTick()
    expect(part("screen-missed").exists()).toBe(false)
  })

  it("offers to keep the mouse before it goes back", async () => {
    open()
    await say(PLACES, state({ holder: "user" }), FRAME)
    expect(part("[data-action='keep']").exists()).toBe(false)
    await say(state({ holder: "user", returns_in: 90 }))
    expect(part("screen-held").text()).toContain("90 s")
    await part("[data-action='keep']").trigger("click")
    expect(socket().sent).toEqual([{ type: "keep" }])
  })

  it("leads to the settings when no place is chosen, and looks again afterwards", async () => {
    open()
    await say({ type: "places", place: "", places: [] })
    socket().onclose()
    await nextTick()
    expect(part("screen-said").text()).toContain("no computer yet")
    await part("[data-action='settings']").trigger("click")
    expect(settings.openSettingsSection).toHaveBeenCalledWith("computer")
    await vi.advanceTimersByTimeAsync(5000)
    expect(sockets.length).toBe(1)
    await part("[data-action='again']").trigger("click")
    expect(sockets.length).toBe(2)
  })

  it("connects again by itself after a break, not after a refusal, and closes with the view", async () => {
    open()
    await say(PLACES, state(), FRAME)
    socket().onclose()
    await vi.advanceTimersByTimeAsync(2100)
    expect(sockets.length).toBe(2)
    await say({ type: "error", data: "not found" })
    socket().onclose()
    await vi.advanceTimersByTimeAsync(5000)
    expect(sockets.length).toBe(2)
    expect(wrapper.text()).toContain("not found")
    await part("[data-action='again']").trigger("click")
    wrapper.unmount()
    expect(socket().closed).toBe(true)
  })

  it("says why a desktop did not start", async () => {
    open()
    await say(PLACES, state({ running: false, size: [] }))
    await part("[data-action='start']").trigger("click")
    await say(state({ running: false, size: [], error: "Docker does not run" }))
    expect(wrapper.find("[role='alert']").text()).toBe("Docker does not run")
    expect(part("[data-action='start']").element.disabled).toBe(false)
  })

  it("names the window the creature works in, and stops its call there", async () => {
    open()
    await say(PLACES, state({ window: null }), FRAME)
    const line = () => wrapper.find("[data-testid='work-window']")
    expect(line().exists()).toBe(false)
    await say(state({ window: { title: "Heart - Krita", users: true } }))
    expect(line().text()).toContain("Heart - Krita")
    expect(wrapper.find("[data-testid='work-window-yours']").exists()).toBe(true)
    expect(wrapper.find("[data-testid='work-window-stop']").exists()).toBe(false)

    const chat = useChatStore()
    vi.spyOn(chat, "stopTask").mockResolvedValue()
    const jobs = {
      do_1: { name: "computer_do", tab: "bob" },
      bash_1: { name: "bash", tab: "alice" },
      do_2: { name: "computer_do[a1b2c3]", tab: "alice" },
    }
    chat.runningJobs = jobs
    session.chat.runningJobs = jobs
    await nextTick()
    await wrapper.get("[data-testid='work-window-stop']").trigger("click")
    expect(chat.stopTask).toHaveBeenCalledWith("do_2")
  })
})
