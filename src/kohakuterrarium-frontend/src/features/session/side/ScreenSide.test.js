import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, onTestFinished, vi } from "vitest"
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
import { _resetSoftKeyboardForTests } from "@/platform/device/useSoftKeyboard"
import { useDensity } from "@/platform/device/useDensity"
import { useHostsStore } from "@/platform/hosts/hosts"
import { createSessionV2, provideSessionV2 } from "@/features/session/model/sessionContext"

import ScreenSide from "./ScreenSide.vue"

let wrapper
let session

/** `screens` gives the places of a creature by its name. */
function open(payload = {}, names = ["alice", "bob"], screens = {}, chat = {}) {
  const Host = defineComponent({
    setup() {
      session = provideSessionV2(
        createSessionV2({
          instance: ref({
            id: "g1",
            creatures: names.map((name) => ({ name, screens: screens[name] })),
            channels: [],
          }),
          instanceId: ref("g1"),
          chat: reactive({ activeTab: "alice", _rootSourceName: "alice", ...chat }),
        }),
      )
      return () => h(ScreenSide, { payload })
    },
  })
  wrapper = mount(Host, { attachTo: document.body, global: { stubs: { ElSelect: true } } })
}

const socket = () => sockets.at(-1)
async function say(...messages) {
  for (const message of messages) {
    socket().onmessage({ data: message instanceof ArrayBuffer ? message : JSON.stringify(message) })
    await vi.advanceTimersByTimeAsync(0)
  }
  await nextTick()
}
/** What the page said beside the messages about the pictures themselves. */
const sent = () => socket().sent.filter((one) => !["view", "shown"].includes(one.type))
const state = (more = {}) => ({
  type: "state",
  place: "linux.docker",
  running: true,
  size: [1280, 800],
  holder: "creature",
  waiting: false,
  doing: false,
  ...more,
})
const PLACES = { type: "places", place: "linux.docker", places: ["linux.docker"] }
const FRAME = new Uint8Array([0xff, 0xd8, 1, 1]).buffer
/** A piece of sound of so many frames, all of one value. */
function soundOf(frames, value) {
  const samples = new Int16Array(2 * frames).fill(value)
  return new Uint8Array([0x4b, 0x54, 0x73, 0, ...new Uint8Array(samples.buffer)]).buffer
}
let decoded
const part = (name) => wrapper.find(name.startsWith("[") ? name : `[data-test='${name}']`)

beforeEach(() => {
  vi.useFakeTimers()
  vi.stubGlobal("matchMedia", () => ({
    matches: false,
    addEventListener() {},
    removeEventListener() {},
  }))
  decoded = vi.fn(async () => ({ width: 640, height: 400, close() {} }))
  vi.stubGlobal("createImageBitmap", decoded)
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      disconnect() {}
    },
  )
  HTMLCanvasElement.prototype.getContext = () => ({ drawImage() {} })
  vi.stubGlobal("requestAnimationFrame", (then) => setTimeout(then, 16))
  setActivePinia(createPinia())
  sockets.length = 0
})
afterEach(() => {
  wrapper.unmount()
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

describe("ScreenSide", () => {
  it("names a program on the slower graphics card, and a seat only the user can open", async () => {
    open()
    const cards = [{ program: "krita.exe", card: "Slow", better: "Fast" }]
    await say(PLACES, state({ cards }), FRAME)
    expect(part("screen-card").text()).toBe("krita runs on Slow, not on the stronger Fast.")
    await say(state({ cards: [] }))
    expect(part("screen-card").exists()).toBe(false)
    expect(part("screen-slow").exists()).toBe(false)
    await say(state({ slow: true }))
    expect(part("screen-slow").exists()).toBe(true)
    const error = "the second Windows seat is not open; only the user can open it"
    await say(state({ running: false, error }))
    expect(wrapper.text()).toContain("Open it in the settings")
  })

  it("shows the screen of the creature it was opened for and starts it once by itself", async () => {
    open({ creature: "bob" })
    expect(socket().path).toBe("/ws/sessions/g1/creatures/bob/screen")
    await say(PLACES, state({ running: false, size: [] }))
    expect(part("screen-picture").exists()).toBe(false)
    expect(sent()).toEqual([{ type: "start" }])
    expect(part("screen-said").text()).toContain("starts")
    expect(part("[data-action='start']").exists()).toBe(false)
    await say(state(), FRAME)
    expect(part("screen-picture").exists()).toBe(true)
    expect(part("screen-picture").attributes("data-shown")).toBe("1")
    // one that ended while it was shown waits for the user
    await say(state({ running: false }))
    expect(part("screen-picture").exists()).toBe(false)
    expect(sent()).toHaveLength(1)
    await part("[data-action='start']").trigger("click")
    expect(sent()).toHaveLength(2)
  })

  it("asks for the next picture once one is shown, and leaves out what is overtaken", async () => {
    open()
    await say(PLACES, state(), FRAME)
    const shown = () => socket().sent.filter((one) => one.type === "shown").length
    expect(shown()).toBe(0)
    vi.advanceTimersByTime(20)
    expect(shown()).toBe(1)
    let finish
    decoded.mockImplementationOnce(() => new Promise((done) => (finish = done)))
    await say(FRAME, FRAME, FRAME)
    // the second is overtaken by the third while the first is drawn
    expect([decoded.mock.calls.length, shown()]).toEqual([2, 2])
    finish({ width: 640, height: 400, close() {} })
    await vi.advanceTimersByTimeAsync(40)
    expect([decoded.mock.calls.length, shown()]).toEqual([3, 4])
    expect(part("screen-picture").attributes("data-shown")).toBe("3")
  })

  it("has a tab for every screen of the session", async () => {
    const both = ["linux.docker", "android"]
    open({}, ["alice", "bob", "carol"], { bob: ["linux.docker"], carol: both })
    // alice, whose conversation is open, has none
    expect(socket().path).toBe("/ws/sessions/g1/creatures/bob/screen")
    await say(PLACES, state())
    const tabs = wrapper.findAll("[data-test='screen-tab']")
    expect(tabs.map((tab) => tab.text())).toEqual(["bob", "carol · Desktop", "carol · Phone"])
    expect(tabs[1].attributes("title")).toBe("carol · Linux desktop in Docker")
    expect(tabs.map((tab) => tab.attributes("aria-selected"))).toEqual(["true", "false", "false"])
    await tabs[2].trigger("click")
    expect(socket().path).toBe("/ws/sessions/g1/creatures/carol/screen?place=android")
  })

  it("takes mouse and keys at once, but during a list of steps only after taking over", async () => {
    open()
    await say(PLACES, state(), FRAME)
    const picture = part("screen-picture")
    picture.element.getBoundingClientRect = () => ({ left: 0, top: 0, width: 640, height: 400 })
    // crossing the picture is no use of it
    await picture.trigger("pointermove", { clientX: 5, clientY: 5 })
    vi.advanceTimersByTime(100)
    expect(sent()).toEqual([])
    await picture.trigger("pointerdown", { clientX: 10, clientY: 10, button: 0 })
    await picture.trigger("pointerup", { clientX: 10, clientY: 10, button: 0 })
    expect(sent().map((one) => one.step.do)).toEqual(["down", "up"])
    await say(state({ holder: "user", in_passing: true }))
    expect(part("screen-held").exists()).toBe(false)
    // while the creature rests too, the screen can be taken for longer than one click
    expect(part("[data-action='take']").exists()).toBe(true)
    await say(state({ holder: "user", in_passing: true, waiting: true }))
    expect(part("screen-held").text()).toContain("alice waits")

    socket().sent.length = 0
    await say(state({ doing: true }))
    expect(part("screen-busy").text()).toContain("alice")
    await picture.trigger("pointerdown", { clientX: 10, clientY: 10, button: 0 })
    await part("screen-keys").trigger("keydown", { key: "a" })
    expect(sent()).toEqual([])
    await part("[data-action='take']").trigger("click")
    await say(state({ holder: "user", in_passing: false, waiting: true }))
    await picture.trigger("pointerdown", { clientX: 10, clientY: 10, button: 0 })
    for (const clientX of [20, 30, 40])
      await picture.trigger("pointermove", { clientX, clientY: 10 })
    await picture.trigger("pointerup", { clientX: 50, clientY: 10, button: 0 })
    await part("screen-keys").trigger("keydown", { key: "s", ctrlKey: true })
    const [taken, ...inputs] = sent()
    expect(taken).toEqual({ type: "take" })
    // the moves between two sendings are one, and none is lost before the button comes up
    expect(inputs.map((one) => one.step)).toEqual([
      { do: "down", x: 20, y: 20, button: "left" },
      { do: "move", x: 80, y: 20 },
      { do: "up", x: 100, y: 20, button: "left" },
      { do: "key", keys: "ctrl+s" },
    ])
    await part("[data-action='give-back']").trigger("click")
    expect(sent().at(-1)).toEqual({ type: "give_back" })
  })

  it("opens the screen used last, and says that the creature is at work until that turn ends", async () => {
    const call = (name, args = {}) => ({ role: "assistant", parts: [{ type: "tool", name, args }] })
    const user = { role: "user" }
    const both = ["linux.docker", "linux.wsl", "browser"]
    const chat = {
      processingByTab: { root: true },
      messagesByTab: { root: [user, call("computer_do"), user, call("browser_act")] },
    }
    open({}, ["alice"], { alice: both }, chat)
    expect(socket().path).toContain("?place=browser")
    // two desktops of one creature need their long names
    expect(wrapper.findAll("[data-test='screen-tab']").map((tab) => tab.text())).toEqual([
      "Linux desktop in Docker",
      "Linux desktop in WSL",
      "Browser",
    ])
    await say({ ...PLACES, places: both }, state({ place: "browser" }), FRAME)
    // the creature thinks between two lists; the picture can be used meanwhile
    expect(part("screen-busy").text()).toContain("alice is at work")
    await part("screen-picture").trigger("pointerdown", { clientX: 1, clientY: 1, button: 0 })
    await part("[data-action='take']").trigger("click")
    expect(sent().map((one) => one.type)).toEqual(["input", "take"])
    await say(state({ place: "browser", holder: "user" }))
    expect(part("screen-busy").exists()).toBe(false)
    expect(part("[data-action='take']").exists()).toBe(false)
    await say(state({ place: "browser" }))
    // the next turn has not come here yet
    session.chat.messagesByTab.root.push(user)
    await nextTick()
    expect(part("screen-busy").exists()).toBe(false)
  })

  it("lets a finger tap, scroll, and drag once it was held", async () => {
    open()
    await say(PLACES, state(), FRAME)
    const picture = part("screen-picture")
    picture.element.getBoundingClientRect = () => ({ left: 0, top: 0, width: 1280, height: 800 })
    const touch = (kind, clientX, clientY, pointerId = 1) =>
      picture.trigger(`pointer${kind}`, { pointerType: "touch", pointerId, clientX, clientY })
    const steps = () =>
      sent()
        .splice(0)
        .map((one) => one.step)
    const clear = () => (socket().sent.length = 0)

    await touch("down", 100, 300)
    expect(steps()).toEqual([])
    await touch("up", 102, 301)
    const at = { x: 100, y: 300, button: "left" }
    expect(steps()).toEqual([
      { do: "down", ...at },
      { do: "up", ...at },
    ])
    clear()
    await touch("down", 100, 300)
    // a second finger is no part of it
    await touch("down", 500, 500, 2)
    await touch("move", 100, 190)
    await touch("move", 100, 40)
    await touch("up", 500, 500, 2)
    await touch("up", 100, 40)
    vi.advanceTimersByTime(1000)
    expect(steps()).toEqual([
      { do: "scroll", x: 100, y: 300, dx: 0, dy: 1 },
      { do: "scroll", x: 100, y: 300, dx: 0, dy: 1 },
    ])
    clear()
    await touch("down", 100, 300)
    vi.advanceTimersByTime(500)
    await touch("move", 200, 300)
    await touch("up", 200, 300)
    expect(steps().map((one) => [one.do, one.x])).toEqual([
      ["down", 100],
      ["move", 200],
      ["up", 200],
    ])
  })

  describe("sound", () => {
    let audio
    beforeEach(() => {
      vi.stubGlobal(
        "AudioContext",
        class {
          currentTime = 1
          destination = {}
          played = []
          constructor() {
            audio = this
          }
          resume() {}
          close() {
            this.closed = true
          }
          createBuffer(_sides, frames, rate) {
            const sides = [new Float32Array(frames), new Float32Array(frames)]
            return { duration: frames / rate, getChannelData: (side) => sides[side] }
          }
          createBufferSource() {
            const player = { connect() {} }
            player.start = (at) => this.played.push([at, player.buffer])
            return player
          }
        },
      )
      audio = null
    })
    const button = () => part("[data-action='sound']")

    it("is off until the user wants it, and is played without gaps and not late", async () => {
      open()
      await say(PLACES, state({ deaf: "" }), FRAME)
      expect(button().attributes("aria-pressed")).toBe("false")
      expect(audio).toBe(null)
      await button().trigger("click")
      expect(sent()).toEqual([{ type: "sound", on: true }])
      const tenth = soundOf(4800, 16384)
      await say(tenth, tenth)
      expect(decoded).toHaveBeenCalledTimes(1)
      const [[first, piece], [second]] = audio.played
      expect(second - first).toBeCloseTo(piece.duration)
      expect(piece.getChannelData(1)[4799]).toBe(0.5)
      // sound that came in a heap would stay behind the picture
      for (let more = 0; more < 20; more++) await say(tenth)
      expect(Math.max(...audio.played.map(([at]) => at))).toBeLessThan(1.8)
      expect(sent().filter((one) => one.type === "heard")).toHaveLength(22)
      await button().trigger("click")
      expect(sent().at(-1)).toEqual({ type: "sound", on: false })
      expect(audio.closed).toBe(true)
    })

    it("is asked for again by a new connection, and is off for another screen", async () => {
      open({}, ["alice", "bob"], { alice: ["linux.docker"], bob: ["linux.docker"] })
      await say(PLACES, state({ deaf: "" }), FRAME)
      await button().trigger("click")
      const old = socket()
      old.onclose({ code: 1006 })
      await vi.advanceTimersByTimeAsync(5000)
      expect(socket()).not.toBe(old)
      await say(PLACES, state({ deaf: "" }))
      expect(sent()).toContainEqual({ type: "sound", on: true })
      await wrapper.findAll("[data-test='screen-tab']")[1].trigger("click")
      await say(PLACES, state({ deaf: "" }), FRAME)
      expect(sent()).toEqual([])
      expect(button().attributes("aria-pressed")).toBe("false")
    })

    it("a browser has no button, and a desk without sound says how to get it", async () => {
      open()
      await say(PLACES, state(), FRAME)
      expect(button().exists()).toBe(false)
      await say(state({ place: "linux.direct", deaf: "sound_server_missing" }))
      await button().trigger("click")
      expect(part("screen-sound").text()).toContain("sudo apt-get install -y pulseaudio")
      expect(sent()).toEqual([])
    })

    it("goes off again when the desk gives none, and says why", async () => {
      open()
      await say(PLACES, state({ deaf: "" }), FRAME)
      await button().trigger("click")
      await say({ type: "muted", error: "no sound server" })
      expect(button().attributes("aria-pressed")).toBe("false")
      expect(wrapper.text()).toContain("no sound server")
    })
  })

  it("leaves a finger on a phone a finger", async () => {
    open({}, ["alice"], { alice: ["android"] })
    await say({ ...PLACES, places: ["android"] }, state({ place: "android" }), FRAME)
    for (const [kind, clientY] of [
      ["down", 300],
      ["move", 100],
      ["up", 100],
    ])
      await part("screen-picture").trigger(`pointer${kind}`, {
        pointerType: "touch",
        pointerId: 1,
        clientX: 100,
        clientY,
      })
    expect(sent().map((one) => one.step.do)).toEqual(["down", "move", "up"])
  })

  it("gives a phone's picture the room of the words and the address while its keyboard types", async () => {
    let keyboard
    window.KohakuBridge = { addKeyboardListener: (told) => (keyboard = told) }
    _resetSoftKeyboardForTests()
    useDensity().setOverride("compact")
    onTestFinished(() => {
      delete window.KohakuBridge
      _resetSoftKeyboardForTests()
      useDensity().setOverride("auto")
    })
    open({ creature: "alice" }, ["alice"], { alice: ["browser"] })
    const tabs = [{ id: "t1", title: "Shop", url: "https://shop.test/" }]
    const browser = { place: "browser", tabs, tab: "t1", doing: true, step: { kind: "wait" } }
    await say({ ...PLACES, places: ["browser"] }, state(browser), FRAME)
    expect(part("screen-doing").exists()).toBe(true)
    await part("[data-action='take']").trigger("click")
    expect(sent()).toContainEqual({ type: "take" })
    // the next list begins while the user still types
    part("screen-keys").element.focus()
    keyboard(true)
    await nextTick()
    const others = () =>
      ["screen-doing", "[data-action='take']", "screen-page"].filter((name) => part(name).exists())
    expect(others()).toEqual([])
    keyboard(false)
    await nextTick()
    expect(others()).toHaveLength(3)
  })

  it("shows the browser before any screen was used, which is there at once", () => {
    open({}, ["alice"], { alice: ["linux.docker", "browser"] })
    expect(socket().path).toContain("?place=browser")
  })

  it("shows the only picture of a new connection that comes while an old one is drawn", async () => {
    open({ creature: "alice" }, ["alice", "bob"], { alice: ["linux.docker"], bob: ["android"] })
    await say(PLACES, state())
    let finish
    decoded.mockImplementationOnce(() => new Promise((done) => (finish = done)))
    await say(FRAME)
    await wrapper.findAll("[data-test='screen-tab']")[1].trigger("click")
    await say(
      { type: "places", place: "android", places: ["android"] },
      state({ place: "android" }),
    )
    await say(FRAME)
    expect(part("screen-picture").exists()).toBe(false)
    finish({ width: 640, height: 400, close() {} })
    await vi.advanceTimersByTimeAsync(40)
    expect(part("screen-picture").exists()).toBe(true)
  })

  it("shows the kept picture of an earlier turn and starts nothing, unless it runs", async () => {
    const payload = { creature: "alice", place: "linux.docker", kept: "/files/screens/a.jpg" }
    open(payload)
    await say(PLACES, state({ running: false, size: [] }))
    expect(sent()).toEqual([])
    expect(wrapper.find("img").attributes("src")).toBe(payload.kept)
    await part("[data-action='start']").trigger("click")
    expect(sent()).toEqual([{ type: "start" }])
    await say(state(), FRAME)
    expect(wrapper.find("img").exists()).toBe(false)
    expect(part("screen-picture").exists()).toBe(true)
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
    expect(sent().map((one) => one.step)).toEqual([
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
    expect(sent()).toEqual([{ type: "keep" }])
  })

  const PAGE = {
    place: "browser",
    tab: "t1",
    tabs: [
      { id: "t1", title: "Shop", url: "https://shop.example/a" },
      { id: "t2", title: "", url: "about:blank" },
    ],
    dialog: null,
    field: null,
    step: null,
    past: [],
  }
  const steps = () => sent().map((one) => one.step)

  it("has the tabs and the address of a browser, and what its page asks", async () => {
    open({ creature: "bob", place: "browser" })
    expect(socket().path).toBe("/ws/sessions/g1/creatures/bob/screen?place=browser")
    await say({ ...PLACES, place: "browser", places: ["browser"] }, state(PAGE), FRAME)
    const line = part("page-address")
    expect(line.element.value).toBe("https://shop.example/a")
    await line.trigger("focus")
    await line.setValue("example.org ")
    // a state that comes meanwhile leaves alone what is being typed
    await say(state({ ...PAGE, waiting: true }))
    expect(line.element.value).toBe("example.org ")
    await wrapper.find("form").trigger("submit")
    await wrapper.findAll("[data-test='page-tab']")[1].trigger("click")
    await wrapper.findAll("[data-test='page-close']")[0].trigger("click")
    await part("[data-action='back']").trigger("click")
    expect(steps()).toEqual([
      { do: "go", url: "example.org" },
      { do: "tab", id: "t2" },
      { do: "close_tab", id: "t1" },
      { do: "history", step: "back" },
    ])

    socket().sent.length = 0
    await say(state({ ...PAGE, dialog: { kind: "prompt", message: "Name?", default: "Ann" } }))
    expect(part("page-dialog").text()).toContain("Name?")
    await part("page-answer").setValue("Eve")
    await part("page-dialog").find("form").trigger("submit")
    await part("[data-action='page-cancel']").trigger("click")
    await say(state({ ...PAGE, field: { kind: "select", choices: ["A", "B"], index: 0 } }))
    await wrapper.findAll("[data-test='page-choice']")[1].trigger("click")
    expect(steps()).toEqual([
      { do: "answer", accept: true, text: "Eve" },
      { do: "answer", accept: false },
      { do: "choose", index: 1 },
    ])
    // what was refused stays to be read, though the next state comes at once
    await say(state({ ...PAGE, error: "not allowed there" }), state({ ...PAGE, waiting: true }))
    expect(part("screen-missed").text()).toBe("not allowed there")
    await vi.advanceTimersByTimeAsync(6100)
    expect(part("screen-missed").exists()).toBe(false)
  })

  it("says where a download went that ended while it is open", async () => {
    open({ creature: "bob", place: "browser" })
    const saved = (id, path, reason = "") =>
      state({ ...PAGE, saved: { id, name: "a.csv", path, reason } })
    await say(PLACES, saved(1, "/w/old.csv"), FRAME)
    expect(part("screen-saved").exists()).toBe(false)
    await say(saved(2, "/w/a.csv"))
    expect(part("screen-saved").text()).toContain("/w/a.csv")
    await part("[data-action='open-saved']").trigger("click")
    await nextTick()
    expect(session.side.value).toMatchObject({ kind: "file", payload: { path: "/w/a.csv" } })
    await part("[data-action='saved-ok']").trigger("click")
    await say(saved(2, "/w/a.csv"))
    expect(part("screen-saved").exists()).toBe(false)
    await say(saved(3, "", "refused: over the limit"))
    expect(part("screen-saved").text()).toContain("over the limit")
    expect(part("[data-action='open-saved']").exists()).toBe(false)
  })

  it("sends the page of a browser the files it asks for, in pieces that wait for the line", async () => {
    open({ creature: "bob", place: "browser" })
    await say(PLACES, state({ ...PAGE, files: { multiple: true } }), FRAME)
    expect(part("page-file").element.multiple).toBe(true)
    await part("[data-action='no-files']").trigger("click")
    expect(steps()).toEqual([{ do: "files", sizes: [] }])

    socket().sent.length = 0
    const large = new File(["x".repeat(256 * 1024), "end"], "large.txt")
    const input = part("page-file")
    Object.defineProperty(input.element, "files", { value: [large, new File([], "none.txt")] })
    socket().bufferedAmount = 1024 * 1024 * 2
    await input.trigger("change")
    await vi.waitFor(() => expect(part("page-files").text()).toContain("large.txt"))
    expect(steps()).toEqual([])
    // the creature began a list of steps while the user looked for the file
    await say(state({ ...PAGE, files: { multiple: true }, doing: true }))
    socket().bufferedAmount = 0
    await vi.advanceTimersByTimeAsync(200)
    expect(steps()).toEqual([])
    await say(state({ ...PAGE, files: { multiple: true } }))
    await vi.waitFor(() => expect(steps().at(-1)?.do).toBe("files"))
    const [first, second, empty, last] = steps()
    expect(atob(first.data)).toBe("x".repeat(256 * 1024))
    expect([second, empty, last]).toEqual([
      { do: "file", file: 0, at: 256 * 1024, name: "large.txt", data: btoa("end") },
      { do: "file", file: 1, at: 0, name: "none.txt", data: "" },
      { do: "files", sizes: [256 * 1024 + 3, 0] },
    ])
    // it is over once the page has them
    expect(part("page-file").exists()).toBe(false)
    await say(state({ ...PAGE, files: { multiple: true }, error: "not whole" }))
    expect(part("page-file").exists()).toBe(true)
    await say(state({ ...PAGE, files: null }))
    expect(part("page-files").exists()).toBe(false)
  })

  it("says what the creature does, and keeps the page's controls still meanwhile", async () => {
    open({ creature: "bob", place: "browser" })
    const doing = { ...PAGE, doing: true, past: [{ kind: "type", target: "Name", length: 3 }] }
    await say(PLACES, state({ ...doing, step: { kind: "click", target: "Send" } }), FRAME)
    expect(part("screen-busy").text()).toContain("bob: clicks “Send”")
    expect(part("screen-before").text()).toContain("types into “Name”")
    expect(part("page-new").element.disabled).toBe(true)
    expect(part("page-address").element.readOnly).toBe(true)
    // a kind of a newer server has no words
    await say(state({ ...doing, step: { kind: "levitate" } }))
    expect(part("screen-busy").text()).toContain("bob is at work")
  })

  it.each([
    ["http://192.168.1.20:8001", true],
    ["https://some.example", false],
    ["http://127.0.0.1:8001", false],
  ])("at %s says that a password can be read on the way: %s", async (url, said) => {
    const hosts = useHostsStore()
    vi.spyOn(hosts, "loginHost", "get").mockReturnValue({ url })
    open()
    await say(PLACES, state({ ...PAGE, field: { kind: "password" } }), FRAME)
    expect(part("screen-open-line").exists()).toBe(said)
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
    // it starts by itself, so there is nothing to press meanwhile
    expect(part("[data-action='start']").exists()).toBe(false)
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
