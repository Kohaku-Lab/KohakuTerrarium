import { mount } from "@vue/test-utils"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { KeepAlive, computed, defineComponent, h, nextTick, reactive, ref } from "vue"

import { createSessionV2 } from "@/features/session/model/sessionContext"

import { useTranscriptViewport } from "./useTranscriptViewport"

// Frames come one after the other without waiting, and the clock moves on with them.
let clock, waiting, cancelled
beforeEach(() => {
  ;[clock, waiting, cancelled] = [performance.now(), [], new Set()]
  let last = 0
  vi.spyOn(performance, "now").mockImplementation(() => clock)
  const draw = () => {
    const due = waiting
    waiting = []
    clock += 16
    for (const [id, callback] of due) if (!cancelled.has(id)) callback(clock)
  }
  vi.stubGlobal("requestAnimationFrame", (callback) => {
    if (!waiting.length) setImmediate(draw)
    waiting.push([++last, callback])
    return last
  })
  vi.stubGlobal("cancelAnimationFrame", (id) => cancelled.add(id))
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

const frame = () => new Promise((resolve) => requestAnimationFrame(() => resolve()))
const settle = async () => {
  await nextTick()
  await frame()
  await nextTick()
}

// A scroll viewport stand-in: jsdom lays nothing out, so the geometry is set by hand.
function fakeViewport({ scrollHeight = 2000, clientHeight = 400 } = {}) {
  return {
    scrollTop: 0,
    scrollHeight,
    clientHeight,
    classList: { add() {} },
    style: {},
    querySelector: () => null,
  }
}

function setup({ keeps = () => undefined, roomBelow } = {}) {
  const chat = reactive({
    messagesByTab: { lead: [{ id: 1, role: "user", content: "hi" }] },
    processingByTab: {},
    historyPageByTab: {},
    _instanceGeneration: 1,
  })
  const positions = new Map()
  let viewport = null
  const Column = defineComponent({
    name: "Column",
    setup() {
      viewport = useTranscriptViewport({
        chat,
        tabKey: computed(() => "lead"),
        instanceId: computed(() => "i1"),
        positions,
        roomBelow,
      })
      return () => h("div")
    },
  })
  const Other = defineComponent({ name: "Other", render: () => h("div") })
  const showColumn = ref(true)
  const wrapper = mount(
    defineComponent({
      render: () =>
        h(KeepAlive, { include: keeps(showColumn.value) }, [
          showColumn.value ? h(Column) : h(Other),
        ]),
    }),
    { attachTo: document.body },
  )
  return {
    chat,
    positions,
    showColumn,
    wrapper,
    get viewport() {
      return viewport
    },
  }
}

describe("useTranscriptViewport in a cached column", () => {
  it("returns a tail-following reader to the tail after a hide, without saving the hidden zero offset", async () => {
    const s = setup()
    const el = fakeViewport()
    s.viewport.handlers.onViewportReady(el)
    await settle()
    expect(el.scrollTop).toBe(2000)
    s.showColumn.value = false
    await nextTick()
    // Detached: the element measures zero while replies keep streaming.
    Object.assign(el, { scrollTop: 0, scrollHeight: 0, clientHeight: 0 })
    s.chat.messagesByTab.lead.push({ id: 2, role: "assistant", content: "streaming" })
    await settle()
    expect(s.positions.get("i1:lead")).not.toBe(0)
    Object.assign(el, { scrollHeight: 2600, clientHeight: 400 })
    s.showColumn.value = true
    await settle()
    expect(el.scrollTop).toBe(2600)
    s.wrapper.unmount()
  })

  it("puts a reader who scrolled up back at their own offset", async () => {
    const s = setup()
    const el = fakeViewport()
    s.viewport.handlers.onViewportReady(el)
    await settle()
    el.scrollTop = 300
    s.viewport.handlers.onScroll()
    await settle()
    expect(s.positions.get("i1:lead")).toBe(300)
    s.showColumn.value = false
    await nextTick()
    Object.assign(el, { scrollTop: 0, scrollHeight: 0, clientHeight: 0 })
    await settle()
    Object.assign(el, { scrollHeight: 2000, clientHeight: 400 })
    s.showColumn.value = true
    await settle()
    expect(el.scrollTop).toBe(300)
    s.wrapper.unmount()
  })
})

describe("useTranscriptViewport with room under the text", () => {
  it("follows the end of the text, as far above the bottom as the reader scrolled it", async () => {
    const roomBelow = ref(0)
    const s = setup({ roomBelow })
    const el = fakeViewport()
    s.viewport.handlers.onViewportReady(el)
    await settle()
    el.scrollTop = 1600
    s.viewport.handlers.onScroll()
    await settle()
    const grow = async (text) => {
      el.scrollHeight += 100
      s.chat.messagesByTab.lead.push({ id: text, role: "assistant", content: text })
      await settle()
      s.viewport.handlers.onScroll()
      await settle()
    }
    // A window opens: the end of the text stays at the bottom, also with new text.
    roomBelow.value = 300
    el.scrollHeight += 300
    await grow("a")
    expect(el.scrollTop).toBe(1700)
    // The reader scrolls the text out from under it, and it stays that far up.
    el.scrollTop = 1900
    s.viewport.handlers.onScroll()
    await settle()
    expect(s.viewport.isNearBottom.value).toBe(true)
    await grow("b")
    expect(el.scrollTop).toBe(2000)
    // It closes, and the browser takes the view back to the end.
    roomBelow.value = 0
    Object.assign(el, { scrollHeight: 2200, scrollTop: 1800 })
    s.viewport.handlers.onScroll()
    await settle()
    expect(s.viewport.isNearBottom.value).toBe(true)
    s.wrapper.unmount()
  })
})

describe("useTranscriptViewport and the way back to the latest message", () => {
  it("reports a reader above the tail, and follows again once asked for the latest", async () => {
    const s = setup()
    const el = fakeViewport()
    s.viewport.handlers.onViewportReady(el)
    await settle()
    expect(s.viewport.isNearBottom.value).toBe(true)
    el.scrollTop = 300
    s.viewport.handlers.onScroll()
    await settle()
    expect(s.viewport.isNearBottom.value).toBe(false)

    s.chat.messagesByTab.lead.push({ id: 2, role: "assistant", content: "more" })
    el.scrollHeight = 2400
    await settle()
    expect(el.scrollTop).toBe(300)

    s.viewport.followAfterSend()
    await settle()
    expect(el.scrollTop).toBe(2400)
    s.chat.messagesByTab.lead.push({ id: 3, role: "assistant", content: "and more" })
    el.scrollHeight = 2800
    await settle()
    expect(el.scrollTop).toBe(2800)
    s.wrapper.unmount()
  })
})

describe("useTranscriptViewport and a reply that comes in large pieces", () => {
  it("still follows when the event of its own scroll arrives after the next piece", async () => {
    const s = setup()
    const el = fakeViewport()
    let top = 0
    Object.defineProperty(el, "scrollTop", {
      get: () => top,
      set: (value) => (top = Math.min(value, el.scrollHeight - el.clientHeight)),
    })
    s.viewport.handlers.onViewportReady(el)
    s.chat.messagesByTab.lead.push({ id: 2, role: "user", content: "write it" })
    for (let i = 0; i < 5; i += 1) await settle()
    expect(el.scrollTop).toBe(1600)
    el.scrollHeight = 2300
    s.viewport.handlers.onScroll()
    s.chat.messagesByTab.lead.push({ id: 3, role: "assistant", content: "a long reply" })
    for (let i = 0; i < 5; i += 1) await settle()
    expect(el.scrollTop).toBe(1900)
    s.wrapper.unmount()
  })

  it("lets go of a view that moved up on its own before the event of it arrives", async () => {
    const s = setup()
    const el = fakeViewport()
    s.viewport.handlers.onViewportReady(el)
    for (let i = 0; i < 6; i += 1) await settle()
    el.scrollTop = 1600
    s.viewport.handlers.onScroll()
    // The browser moves the view on between the event and the next frame.
    el.scrollTop = 1575
    await settle()
    s.viewport.handlers.onScroll()
    await settle()
    s.chat.messagesByTab.lead.push({ id: 2, role: "assistant", content: "more" })
    for (let i = 0; i < 5; i += 1) await settle()
    expect(el.scrollTop).toBe(1575)
    s.wrapper.unmount()
  })

  it("lets a finger that drags up slowly go, and follows again once back near the end", async () => {
    const s = setup()
    const el = fakeViewport()
    let top = 0
    Object.defineProperty(el, "scrollTop", {
      get: () => top,
      set: (value) => (top = Math.min(value, el.scrollHeight - el.clientHeight)),
    })
    s.viewport.handlers.onViewportReady(el)
    const more = async (id) => {
      s.chat.messagesByTab.lead.push({ id, role: "assistant", content: "more" })
      el.scrollHeight += 40
      for (let i = 0; i < 5; i += 1) await settle()
    }
    await more(2)
    for (let i = 0; i < 24; i += 1) await settle()
    expect(el.scrollTop).toBe(1640)

    s.viewport.handlers.onTouchStart({ touches: [{ clientY: 100 }] })
    s.viewport.handlers.onTouchMove({ touches: [{ clientY: 110 }] })
    el.scrollTop = 1630
    s.viewport.handlers.onScroll()
    await settle()
    await more(3)
    expect(el.scrollTop).toBe(1630)

    el.scrollTop = 1660
    s.viewport.handlers.onScroll()
    await settle()
    await more(4)
    expect(el.scrollTop).toBe(1720)
    s.wrapper.unmount()
  })
})

describe("useTranscriptViewport and a view at the end that moves up a little", () => {
  async function open() {
    const s = setup()
    const el = fakeViewport()
    let top = 0
    Object.defineProperty(el, "scrollTop", {
      get: () => top,
      set: (value) => (top = Math.min(value, el.scrollHeight - el.clientHeight)),
    })
    el.contains = () => true
    s.viewport.handlers.onViewportReady(el)
    for (let i = 0; i < 24; i += 1) await settle()
    return { s, el }
  }

  it.each([
    ["is written on", 30],
    ["stands still", 0],
  ])("goes back while a text %s that was lower for a moment", async (_, grown) => {
    const { s, el } = await open()
    Object.assign(el, { scrollTop: 1574, scrollHeight: 2000 + grown })
    s.viewport.handlers.onScroll()
    await settle()
    expect([el.scrollTop, s.viewport.isNearBottom.value]).toEqual([1600 + grown, true])
    s.wrapper.unmount()
  })

  const on = (name, more) => Object.assign(new Event(name, { bubbles: true }), more)
  it.each([
    ["the middle button", [on("pointerdown", { button: 1 }), on("pointerup", { button: 1 })]],
    ["Tab", [on("keydown", { key: "Tab" }), on("focusin")]],
  ])("lets a reader go who moved it with %s", async (_, sign) => {
    const { s, el } = await open()
    for (const event of sign) document.body.dispatchEvent(event)
    el.scrollTop = 1574
    s.viewport.handlers.onScroll()
    await settle()
    expect([el.scrollTop, s.viewport.isNearBottom.value]).toEqual([1574, false])
    s.wrapper.unmount()
  })
})

describe("useTranscriptViewport and a reader who turns to the end of a growing answer", () => {
  async function above() {
    const s = setup()
    const el = fakeViewport()
    // The answer starts at 1500 and ends with the view.
    const row = { isConnected: true, getBoundingClientRect: () => ({ top: 1500 - el.scrollTop }) }
    el.getBoundingClientRect = () => ({ top: 0 })
    el.querySelectorAll = () => [row]
    Object.assign(el, { contains: () => false, children: [] })
    s.viewport.handlers.onViewportReady(el)
    await settle()
    s.viewport.handlers.onWheel({ deltaY: -100 })
    el.scrollTop = 1000
    s.viewport.handlers.onScroll()
    await settle()
    expect(s.viewport.isNearBottom.value).toBe(false)
    const scrollTo = async (top) => {
      el.scrollTop = top
      s.viewport.handlers.onScroll()
      el.scrollHeight += 300
      s.chat.messagesByTab.lead.push({ id: top, role: "assistant", content: "more" })
      for (let i = 0; i < 5; i += 1) await settle()
    }
    return { s, el, scrollTo }
  }

  it("lets go of the end for a small turn of the wheel that a busy page draws late", async () => {
    const s = setup()
    const el = Object.assign(fakeViewport(), { contains: () => false, children: [] })
    let top = 0
    Object.defineProperty(el, "scrollTop", {
      get: () => top,
      set: (to) => (top = Math.min(to, el.scrollHeight - el.clientHeight)),
    })
    s.viewport.handlers.onViewportReady(el)
    for (let i = 0; i < 5; i += 1) await settle()
    expect(top).toBe(1600)
    const at = performance.now()
    const now = vi.spyOn(performance, "now").mockReturnValue(at)
    s.viewport.handlers.onWheel({ deltaY: -60 })
    now.mockReturnValue(at + 900)
    el.scrollTop = 1540
    s.viewport.handlers.onScroll()
    await settle()
    expect([s.viewport.isNearBottom.value, top]).toEqual([false, 1540])
    now.mockRestore()
    s.wrapper.unmount()
  })

  it("follows again from the end as it stood when the wheel turned", async () => {
    const { s, el, scrollTo } = await above()
    s.viewport.handlers.onWheel({ deltaY: 600 })
    await scrollTo(1300)
    expect(s.viewport.isNearBottom.value).toBe(false)
    await scrollTo(1600)
    expect(s.viewport.isNearBottom.value).toBe(true)
    expect(el.scrollTop).toBe(el.scrollHeight)
    s.wrapper.unmount()
  })

  it("stays at the end when the text gets shorter just after the wheel turned", async () => {
    const { s, el } = await above()
    s.viewport.handlers.onWheel({ deltaY: -100 })
    s.viewport.handlers.onWheel({ deltaY: 600 })
    el.scrollTop = 1600
    s.viewport.handlers.onScroll()
    await settle()
    expect(s.viewport.isNearBottom.value).toBe(true)
    // The line of what it does now goes, and the browser takes the view back by as much.
    Object.assign(el, { scrollHeight: el.scrollHeight - 26, scrollTop: el.scrollTop - 26 })
    s.viewport.handlers.onScroll()
    await settle()
    expect(s.viewport.isNearBottom.value).toBe(true)
    s.wrapper.unmount()
  })

  it("leaves one alone who turned back up on the way", async () => {
    const { s, el, scrollTo } = await above()
    s.viewport.handlers.onWheel({ deltaY: 600 })
    await scrollTo(1300)
    s.viewport.handlers.onWheel({ deltaY: -1 })
    await scrollTo(1600)
    expect(el.scrollTop).toBe(1600)
    s.wrapper.unmount()
  })
})

describe("useTranscriptViewport and rows that grow once in view", () => {
  // A row off screen has a guessed height and takes its real one a frame after it is reached.
  // Rows above that turn out shorter than guessed move the view up by `up` in the same frame.
  function growingViewport(growth, { up = 0, onMove = () => {} } = {}) {
    const el = fakeViewport()
    let top = 0
    let grown = false
    Object.defineProperty(el, "scrollTop", {
      get: () => top,
      set(value) {
        top = Math.min(value, el.scrollHeight - el.clientHeight)
        if (!grown && value >= el.scrollHeight) {
          grown = true
          requestAnimationFrame(() => {
            el.scrollHeight += growth
            top -= up
            if (up) onMove()
          })
        }
      },
    })
    return el
  }

  it("ends at the real end, so a tall prompt's buttons are in view", async () => {
    const s = setup()
    const el = growingViewport(300)
    s.viewport.handlers.onViewportReady(el)
    for (let i = 0; i < 5; i += 1) await settle()
    expect(el.scrollHeight).toBe(2300)
    expect(el.scrollTop).toBe(1900)
    expect(s.viewport.isNearBottom.value).toBe(true)
    s.wrapper.unmount()
  })

  it("ends at the real end when the rows above get shorter and those in view taller", async () => {
    const s = setup()
    const el = growingViewport(33, { up: 2, onMove: () => s.viewport.handlers.onScroll() })
    s.viewport.handlers.onViewportReady(el)
    for (let i = 0; i < 5; i += 1) await settle()
    expect(el.scrollTop).toBe(1633)
    expect(s.viewport.isNearBottom.value).toBe(true)
    s.wrapper.unmount()
  })

  const key = (init) => new KeyboardEvent("keydown", { bubbles: true, ...init })
  it.each([
    ["the scroll bar", (view) => view.dispatchEvent(new Event("pointerdown", { bubbles: true }))],
    ["a finger", (view) => view.dispatchEvent(new Event("touchstart", { bubbles: true }))],
    ["a key after a click in the text", () => document.body.dispatchEvent(key({ key: "ArrowUp" }))],
    ["shift and space", () => document.body.dispatchEvent(key({ key: " ", shiftKey: true }))],
  ])("leaves the view where %s moved it while rows grow", async (_, act) => {
    const s = setup()
    const element = document.body.appendChild(document.createElement("div"))
    const el = growingViewport(33, { up: 12, onMove: () => s.viewport.handlers.onScroll() })
    el.contains = (node) => node === element
    s.viewport.handlers.onViewportReady(el)
    await nextTick()
    act(element)
    for (let i = 0; i < 5; i += 1) await settle()
    expect(el.scrollTop).toBe(1588)
    expect(s.viewport.isNearBottom.value).toBe(false)
    s.wrapper.unmount()
    element.remove()
  })

  it("lets a reader who scrolls up in the meantime go", async () => {
    const s = setup()
    const el = growingViewport(300)
    s.viewport.handlers.onViewportReady(el)
    await nextTick()
    el.scrollTop = 900
    s.viewport.handlers.onScroll()
    for (let i = 0; i < 5; i += 1) await settle()
    expect(el.scrollTop).toBe(900)
    s.wrapper.unmount()
  })
})

describe("useTranscriptViewport following the end while earlier messages arrive", () => {
  it("does not take a reader who scrolled up back to the end", async () => {
    const s = setup()
    const el = fakeViewport()
    s.viewport.handlers.onViewportReady(el)
    await nextTick()
    el.scrollTop = 900
    s.viewport.handlers.onScroll()
    // A page added above in the same frame moves the offset past where the end was.
    Object.assign(el, { scrollHeight: 3500, scrollTop: 2400 })
    for (let i = 0; i < 5; i += 1) await settle()
    expect(el.scrollTop).toBe(2400)
    s.wrapper.unmount()
  })
})

describe("useTranscriptViewport with the render window full", () => {
  const ROW = 100

  afterEach(() => vi.unstubAllGlobals())

  // Like a browser: the offset is clamped, and rows leaving above it take their height off it.
  async function open(count = 200) {
    vi.stubGlobal("requestIdleCallback", (callback) => setTimeout(callback))
    vi.stubGlobal("cancelIdleCallback", clearTimeout)
    const s = setup()
    s.chat.historyPageByTab.lead = { historyId: "h", initialized: true, hasOlder: false }
    const row = (id) => ({ id: `r${id}`, role: "user", content: `m ${id}` })
    s.chat.messagesByTab.lead = Array.from({ length: count }, (_, i) => row(i))
    let top = 0
    const max = () => el.scrollHeight - el.clientHeight
    const el = {
      clientHeight: 400,
      get scrollHeight() {
        return s.viewport.windowMessages.value.length * ROW
      },
      get scrollTop() {
        return Math.min(top, max())
      },
      set scrollTop(value) {
        top = Math.max(0, Math.min(value, max()))
      },
      classList: { add() {} },
      style: {},
      querySelector: () => null,
    }
    s.viewport.handlers.onViewportReady(el)
    await vi.waitFor(() =>
      expect(s.viewport.windowMessages.value).toHaveLength(Math.min(count, 200)),
    )
    for (let i = 0; i < 6; i += 1) await settle()
    let start = s.viewport.windowStart.value
    const layout = async () => {
      await nextTick()
      const before = el.scrollTop
      const gone = s.viewport.windowStart.value - start
      start = s.viewport.windowStart.value
      if (gone > 0) el.scrollTop = before - gone * ROW
      if (gone > 0) s.viewport.handlers.onScroll()
      for (let i = 0; i < 3; i += 1) await settle()
    }
    const add = async (n = 1) => {
      for (let i = 0; i < n; i += 1) s.chat.messagesByTab.lead.push(row(`new-${i}`))
      await layout()
    }
    return { s, el, add, layout, fromEnd: () => max() - el.scrollTop }
  }

  it("follows a sent message and its reply while the oldest rows leave", async () => {
    const { s, add, fromEnd } = await open()
    s.viewport.followAfterSend()
    await add()
    expect(fromEnd()).toBe(0)
    await add(3)
    expect(fromEnd()).toBe(0)
    expect(s.viewport.isNearBottom.value).toBe(true)
    expect(s.viewport.windowStart.value).toBe(4)
    s.wrapper.unmount()
  })

  it.each([
    ["that rests", false],
    ["that was just scrolled up", true],
  ])(
    "reaches the end from a view above it %s, when that drops the extra rows",
    async (_, turns) => {
      const { s, el, layout, fromEnd } = await open(300)
      el.scrollTop = 5000
      s.viewport.handlers.onScroll()
      s.viewport.enterHistoryAt(40)
      await layout()
      if (turns) s.viewport.handlers.onWheel({ deltaY: -1 })
      s.viewport.followAfterSend()
      await layout()
      expect(s.viewport.windowStart.value).toBe(100)
      expect(fromEnd()).toBe(0)
      s.wrapper.unmount()
    },
  )

  it("lets a gesture win over a row that leaves at the same moment", async () => {
    const { s, el } = await open()
    s.viewport.handlers.onWheel({ deltaY: -150 })
    s.chat.messagesByTab.lead.push({ id: "new", role: "user", content: "new" })
    await nextTick()
    const at = el.scrollTop - ROW - 150
    el.scrollTop = at
    s.viewport.handlers.onScroll()
    for (let i = 0; i < 4; i += 1) await settle()
    expect(el.scrollTop).toBe(at)
    expect(s.viewport.isNearBottom.value).toBe(false)
    s.wrapper.unmount()
  })

  it("stays at the end when rows above it get shorter", async () => {
    const { s, el, fromEnd } = await open(50)
    s.chat.messagesByTab.lead.splice(5, 2)
    s.viewport.handlers.onScroll()
    await settle()
    expect(fromEnd()).toBe(0)
    expect(s.viewport.isHistoryMode.value).toBe(false)
    s.wrapper.unmount()
  })

  it("still lets a reader who scrolls up go, with new rows arriving", async () => {
    const { s, el, add } = await open()
    await add()
    el.scrollTop -= 600
    const at = el.scrollTop
    s.viewport.handlers.onScroll()
    await settle()
    await add(2)
    expect(el.scrollTop).toBe(at)
    expect(s.viewport.isNearBottom.value).toBe(false)
    s.wrapper.unmount()
  })
})

describe("useTranscriptViewport across a session switch", () => {
  const message = (i) => ({ id: `m${i}`, role: i % 2 ? "assistant" : "user", content: `m ${i}` })

  // Switching session tabs unmounts the whole shell; only the scoped chat store survives.
  function mountShell(chat) {
    let viewport = null
    const wrapper = mount(
      defineComponent({
        setup() {
          const ctx = createSessionV2({ instance: ref({ id: "i1" }), instanceId: ref("i1"), chat })
          viewport = useTranscriptViewport({
            chat,
            tabKey: computed(() => "lead"),
            instanceId: computed(() => "i1"),
            positions: ctx.column.scrollPositions,
          })
          return () => h("div")
        },
      }),
    )
    return { wrapper, viewport }
  }

  function longChat() {
    return reactive({
      messagesByTab: { lead: Array.from({ length: 1000 }, (_, i) => message(i)) },
      processingByTab: {},
      historyPageByTab: {},
      _instanceGeneration: 1,
    })
  }

  it("brings a reader back to their offset and history window", async () => {
    const chat = longChat()
    let shell = mountShell(chat)
    shell.viewport.handlers.onViewportReady(fakeViewport())
    await settle()
    const start = shell.viewport.windowStart.value
    const el = shell.viewport.viewportEl.value
    el.scrollTop = 900
    shell.viewport.handlers.onScroll()
    await settle()
    shell.wrapper.unmount()
    // Replies arriving meanwhile move the tail window past where the reader was.
    for (let i = 1000; i < 1050; i++) chat.messagesByTab.lead.push(message(i))

    shell = mountShell(chat)
    const back = fakeViewport()
    shell.viewport.handlers.onViewportReady(back)
    await settle()
    expect(shell.viewport.windowStart.value).toBe(start)
    expect(back.scrollTop).toBe(900)
    shell.wrapper.unmount()
  })

  it("brings a reader who was following the tail back to the new tail", async () => {
    const chat = longChat()
    let shell = mountShell(chat)
    shell.viewport.handlers.onViewportReady(fakeViewport())
    await settle()
    shell.wrapper.unmount()
    for (let i = 1000; i < 1050; i++) chat.messagesByTab.lead.push(message(i))

    shell = mountShell(chat)
    const back = fakeViewport({ scrollHeight: 2600 })
    shell.viewport.handlers.onViewportReady(back)
    await settle()
    expect(back.scrollTop).toBe(2600)
    shell.wrapper.unmount()
  })
})

describe("useTranscriptViewport and content that loads late", () => {
  afterEach(() => vi.unstubAllGlobals())

  async function open() {
    const observed = new Map()
    vi.stubGlobal(
      "ResizeObserver",
      class {
        constructor(callback) {
          this.callback = callback
        }
        observe(el) {
          observed.set(el, this.callback)
        }
        disconnect() {}
      },
    )
    const el = document.createElement("div")
    const content = el.appendChild(document.createElement("div"))
    let height = 2000
    Object.defineProperty(el, "scrollHeight", { get: () => height })
    Object.defineProperty(el, "clientHeight", { value: 400 })
    const s = setup()
    s.viewport.handlers.onViewportReady(el)
    for (let i = 0; i < 6; i += 1) await settle()
    const grow = async (px) => {
      height += px
      observed.get(content)()
      await settle()
    }
    return { s, el, content, grow }
  }

  it("leaves the view alone for a reader above, and for what a click opened", async () => {
    const { s, el, content, grow } = await open()
    content.click()
    await grow(300)
    expect(el.scrollTop).toBe(2000)
    s.viewport.followAfterSend()
    await settle()
    expect(el.scrollTop).toBe(2300)
    for (let i = 0; i < 6; i += 1) await settle()
    await grow(100)
    expect(el.scrollTop).toBe(2400)

    el.scrollTop = 700
    s.viewport.handlers.onScroll()
    await settle()
    await grow(900)
    expect(el.scrollTop).toBe(700)
    s.wrapper.unmount()
  })

  it("leaves a reader who reads down through what they opened", async () => {
    const { s, el, content, grow } = await open()
    s.chat.messagesByTab.lead.push({ id: 2, role: "assistant", content: "a tool ran" })
    for (let i = 0; i < 6; i += 1) await settle()
    content.click()
    await grow(1500)
    el.scrollTop = 2100
    s.viewport.handlers.onScroll()
    await settle()
    s.chat.messagesByTab.lead.push({ id: 3, role: "assistant", content: "more" })
    for (let i = 0; i < 6; i += 1) await settle()
    expect(el.scrollTop).toBe(2100)
    s.wrapper.unmount()
  })
})

describe("useTranscriptViewport width changes", () => {
  function watchedViewport(rect, { height: firstHeight = 400, content = 2000 } = {}) {
    const observed = []
    vi.stubGlobal(
      "ResizeObserver",
      class {
        constructor(callback) {
          this.callback = callback
        }
        observe(target) {
          observed.push({ target, callback: this.callback })
        }
        disconnect() {}
      },
    )
    const el = document.createElement("div")
    const paragraph = document.createElement("p")
    el.appendChild(paragraph)
    let width = 800
    let height = firstHeight
    Object.defineProperty(el, "clientWidth", { get: () => width })
    Object.defineProperty(el, "scrollHeight", { value: content, configurable: true })
    Object.defineProperty(el, "clientHeight", { get: () => height })
    el.getBoundingClientRect = () => ({ top: 100, bottom: 500, height: 400 })
    paragraph.getBoundingClientRect = () => ({
      top: rect.top,
      bottom: rect.top + rect.height,
      height: rect.height,
    })
    document.body.appendChild(el)
    return {
      el,
      /** A height the observers have not heard of yet. */
      setHeight: (next) => (height = next),
      resize: (next, nextHeight = height) => {
        // The content is resized only by a new width.
        const reflows = next !== width
        width = next
        height = nextHeight
        for (const { target, callback } of observed) if (reflows || target === el) callback()
      },
    }
  }

  afterEach(() => vi.unstubAllGlobals())

  it("keeps a reader on the tail when the column is resized", async () => {
    const s = setup()
    const { el, resize } = watchedViewport({ top: 0, height: 100 })
    s.viewport.handlers.onViewportReady(el)
    await settle()
    for (let i = 0; i < 6; i += 1) await settle()
    // The text that flows anew moves the view with it.
    el.scrollTop = 1500
    resize(500)
    expect(el.scrollTop).toBe(2000)
    // Rows above the view had a guessed height; the narrower ones are taller once drawn.
    Object.defineProperty(el, "scrollHeight", { value: 2400, configurable: true })
    await settle()
    expect(el.scrollTop).toBe(2400)
    s.wrapper.unmount()
  })

  it("keeps the same line at the top for a reader above the tail", async () => {
    const s = setup()
    const rect = { top: -100, height: 400 }
    const { el, resize } = watchedViewport(rect)
    s.viewport.handlers.onViewportReady(el)
    await settle()
    el.scrollTop = 300
    s.viewport.handlers.onScroll()
    await settle()
    // Narrower: the paragraph reflows to twice the height and starts lower.
    Object.assign(rect, { top: 40, height: 800 })
    resize(500)
    expect(el.scrollTop).toBe(300 + 340)
    s.wrapper.unmount()
  })

  it("shows the end again when a growing composer takes height from the view", async () => {
    const s = setup()
    const { el, resize } = watchedViewport({ top: 0, height: 100 })
    s.viewport.handlers.onViewportReady(el)
    for (let i = 0; i < 6; i += 1) await settle()
    el.scrollTop = 1600
    resize(800, 300)
    expect(el.scrollTop).toBe(2000)
    // The space under the last row shrank and grew back within the frame.
    el.scrollTop = 1974
    s.viewport.handlers.onScroll()
    await settle()
    expect(el.scrollTop).toBe(2000)
    expect(s.viewport.isHistoryMode.value).toBe(false)

    for (let i = 0; i < 6; i += 1) await settle()
    el.scrollTop = 900
    s.viewport.handlers.onScroll()
    await settle()
    resize(800, 200)
    expect(el.scrollTop).toBe(900)
    s.wrapper.unmount()
  })

  it.each([["before"], ["after"]])(
    "stays at the end when a closing keyboard makes the view taller and an approval lower again, its scroll event %s the resize",
    async (order) => {
      const s = setup()
      const { el, resize, setHeight } = watchedViewport(
        { top: 0, height: 100 },
        { height: 214, content: 346 },
      )
      s.viewport.handlers.onViewportReady(el)
      for (let i = 0; i < 24; i += 1) await settle()
      expect(s.viewport.isNearBottom.value).toBe(true)
      // Everything fitted for a moment, so the browser put the offset to 0.
      el.scrollTop = 0
      if (order === "after") resize(800, 259)
      else setHeight(259)
      s.viewport.handlers.onScroll()
      if (order === "before") resize(800, 259)
      for (let i = 0; i < 6; i += 1) await settle()
      expect(el.scrollTop).toBe(346)
      expect(s.viewport.isHistoryMode.value).toBe(false)
      s.wrapper.unmount()
    },
  )
})

describe("useTranscriptViewport loading earlier messages", () => {
  const ROW = 100
  let shell
  afterEach(() => {
    shell?.wrapper.unmount()
    shell = null
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  // Every mounted message is ROW px high; older pages hold `perPage` messages each.
  function start({ pages = 6, perPage = 5, loaded = 5, turnPages = 0, processing = false } = {}) {
    const idle = []
    vi.stubGlobal("requestIdleCallback", (callback) => idle.push(callback))
    vi.stubGlobal("cancelIdleCallback", (id) => (idle[id - 1] = null))
    let left = pages
    let first = 1000
    const rows = (n) =>
      Array.from({ length: n }, () => {
        first -= 1
        return { id: `m${first}`, role: "user", content: `m ${first}` }
      }).reverse()
    const chat = reactive({
      messagesByTab: { lead: rows(loaded) },
      processingByTab: { lead: processing },
      historyPageByTab: { lead: { historyId: "h", initialized: true, hasOlder: pages > 0 } },
      _historyLoaded: true,
      _instanceGeneration: 1,
      wsStatus: "open",
      _controllerForTab: () => ({ isCurrent: () => false }),
      historyHoldsNewestTurn: () => pages - left >= turnPages,
      prefetchOlderHistory: vi.fn(async () => ({ cached: true })),
      materializeOlderHistory: vi.fn((tab, beforeApply) => {
        beforeApply?.()
        left -= 1
        chat.messagesByTab.lead = [...rows(perPage), ...chat.messagesByTab.lead]
        chat.historyPageByTab.lead = { ...chat.historyPageByTab.lead, hasOlder: left > 0 }
        return { applied: true }
      }),
      ensureVisibleHistory: vi.fn(async () => true),
    })
    let viewport = null
    const wrapper = mount(
      defineComponent({
        setup() {
          viewport = useTranscriptViewport({
            chat,
            tabKey: computed(() => "lead"),
            instanceId: computed(() => "i1"),
          })
          return () => h("div")
        },
      }),
    )
    const el = {
      scrollTop: 0,
      clientHeight: 400,
      get scrollHeight() {
        return Math.max(400, viewport.windowMessages.value.length * ROW)
      },
      classList: { add() {} },
      style: {},
      querySelector: () => null,
    }
    viewport.handlers.onViewportReady(el)
    shell = { chat, viewport, wrapper, el }
    shell.idle = async () => {
      for (let quiet = 0; quiet < 3; ) {
        await settle()
        const at = idle.findIndex(Boolean)
        if (at < 0) quiet += 1
        else {
          const callback = idle[at]
          idle[at] = null
          callback()
        }
      }
    }
    shell.scrollTo = (top) => {
      el.scrollTop = top
      viewport.handlers.onScroll()
    }
    return shell
  }

  it("fills a short conversation until there is something to scroll", async () => {
    const s = start({ loaded: 1, perPage: 1, pages: 30 })
    await s.idle()
    expect(s.el.scrollHeight).toBeGreaterThanOrEqual(3 * s.el.clientHeight)
    // The reader stays on the tail, and the rest waits for them to scroll.
    expect(s.el.scrollTop).toBe(s.el.scrollHeight)
    expect(s.viewport.earlierState.value).toBe("more")
  })

  it("opens a long conversation with its end, and mounts the rest while nothing happens", async () => {
    const s = start({ loaded: 150, pages: 0 })
    s.el.clientHeight = 1800
    await settle()
    // The view is full before the first idle moment.
    expect(s.el.scrollHeight).toBeGreaterThanOrEqual(1800)
    expect(s.viewport.windowMessages.value.length).toBeLessThan(30)
    expect(s.viewport.windowMessages.value.at(-1).id).toBe("m999")
    await s.idle()
    expect(s.viewport.windowMessages.value).toHaveLength(150)
    expect(s.el.scrollTop).toBe(s.el.scrollHeight)
  })

  it("mounts what is above only for a reader who scrolls up where that takes long", async () => {
    const s = start({ loaded: 150, pages: 3 })
    let now = 0
    vi.spyOn(performance, "now").mockImplementation(() => (now += 60))
    await s.idle()
    const opened = s.viewport.windowMessages.value.length
    expect(opened).toBeLessThan(50)
    expect(s.chat.messagesByTab.lead).toHaveLength(150)
    s.scrollTo(100)
    await s.idle()
    expect(s.viewport.windowMessages.value.length).toBeGreaterThan(opened)
  })

  it("mounts nothing for a key that moves the caret of a field among the messages", async () => {
    const s = start({ loaded: 150, pages: 3 })
    let now = 0
    vi.spyOn(performance, "now").mockImplementation(() => (now += 60))
    await s.idle()
    s.scrollTo(100)
    // A slow computer takes more frames to have enough above the reader.
    for (let i = 0; i < 3; i += 1) await s.idle()
    const opened = s.viewport.windowMessages.value.length
    const press = async (target) => {
      s.el.scrollTop = 0
      s.viewport.handlers.onKeydown({ key: "ArrowUp", target })
      await s.idle()
    }
    await press(document.createElement("textarea"))
    expect(s.viewport.windowMessages.value).toHaveLength(opened)
    await press(document.createElement("div"))
    expect(s.viewport.windowMessages.value.length).toBeGreaterThan(opened)
  })

  it("loads a running turn from its start while its text keeps changing the history", async () => {
    const s = start({ loaded: 40, perPage: 1, pages: 9, turnPages: 7, processing: true })
    await s.idle()
    expect(s.chat.historyHoldsNewestTurn("lead")).toBe(true)
    expect(s.chat.materializeOlderHistory).toHaveBeenCalledTimes(7)
  })

  it("loads ahead of the reader and keeps the view where it was", async () => {
    const s = start({ loaded: 40, pages: 3 })
    await s.idle()
    s.chat.materializeOlderHistory.mockClear()
    s.scrollTo(1500)
    await settle()
    expect(s.chat.materializeOlderHistory).not.toHaveBeenCalled()
    s.scrollTo(700)
    await settle()
    await settle()
    // Four rows of the page put the reader at 1100 px, past the 800 px that start a load.
    expect(s.chat.materializeOlderHistory).toHaveBeenCalledTimes(1)
    expect(s.el.scrollTop).toBe(1100)
  })

  it("goes on by itself until the beginning when the pages add little", async () => {
    const s = start({ loaded: 40, perPage: 1, pages: 12 })
    await s.idle()
    s.scrollTo(0)
    await s.idle()
    for (let i = 0; i < 12; i++) {
      s.scrollTo(Math.max(0, s.el.scrollTop - 900))
      await s.idle()
    }
    expect(s.chat.historyPageByTab.lead.hasOlder).toBe(false)
    expect(s.viewport.earlierState.value).toBe("start")
  })

  it("reads back page by page to a message, and gives up at the beginning", async () => {
    const s = start({ loaded: 40, pages: 5 })
    const first = () => s.chat.messagesByTab.lead[0].id
    const oldest = Number(first().slice(1))
    const find = (id) => () => s.chat.messagesByTab.lead.find((row) => row.id === id)
    const wanted = `m${oldest - 12}`
    expect((await s.viewport.readBackTo(find(wanted))).id).toBe(wanted)
    expect(s.chat.historyPageByTab.lead.hasOlder).toBe(true)
    expect(await s.viewport.readBackTo(find("none"))).toBe(null)
    expect(s.chat.historyPageByTab.lead.hasOlder).toBe(false)
  })

  it("stops at a failure until the reader retries", async () => {
    vi.spyOn(console, "warn").mockImplementation(() => {})
    const s = start({ loaded: 40, pages: 3 })
    await s.idle()
    s.chat.prefetchOlderHistory.mockClear()
    s.chat.prefetchOlderHistory.mockRejectedValue(new Error("offline"))
    s.scrollTo(300)
    await settle()
    expect(s.viewport.earlierState.value).toBe("failed")
    s.scrollTo(200)
    await settle()
    expect(s.chat.prefetchOlderHistory).toHaveBeenCalledTimes(1)
    s.chat.prefetchOlderHistory.mockResolvedValue({ cached: true })
    const before = s.chat.messagesByTab.lead.length
    await s.viewport.loadEarlier()
    expect(s.viewport.earlierState.value).not.toBe("failed")
    expect(s.chat.messagesByTab.lead.length).toBeGreaterThan(before)
  })

  it("reports a conversation whose first load failed and loads it again on retry", async () => {
    const s = start({ loaded: 0, pages: 0 })
    s.chat.historyPageByTab.lead = { pending: true }
    expect(s.viewport.earlierState.value).toBe("loading")
    s.chat.historyPageByTab.lead = { pending: false, loadFailed: true }
    expect(s.viewport.earlierState.value).toBe("failed")
    await s.viewport.loadEarlier()
    expect(s.chat.ensureVisibleHistory).toHaveBeenCalledWith("lead")
  })
})
