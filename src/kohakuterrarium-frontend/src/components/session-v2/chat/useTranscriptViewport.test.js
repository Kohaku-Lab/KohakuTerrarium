import { mount } from "@vue/test-utils"
import { afterEach, describe, expect, it, vi } from "vitest"
import { KeepAlive, computed, defineComponent, h, nextTick, reactive, ref } from "vue"

import { createSessionV2 } from "@/components/session-v2/model/sessionContext"

import { useTranscriptViewport } from "./useTranscriptViewport"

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
    querySelector: () => null,
  }
}

function setup() {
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
      })
      return () => h("div")
    },
  })
  const Other = defineComponent({ name: "Other", render: () => h("div") })
  const showColumn = ref(true)
  const wrapper = mount(
    defineComponent({
      render: () => h(KeepAlive, null, [showColumn.value ? h(Column) : h(Other)]),
    }),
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

describe("useTranscriptViewport and rows that grow once in view", () => {
  // A row off screen has a guessed height and takes its real one a frame after it is reached.
  function growingViewport(growth) {
    const el = fakeViewport()
    let top = 0
    let grown = false
    Object.defineProperty(el, "scrollTop", {
      get: () => top,
      set(value) {
        top = Math.min(value, el.scrollHeight - el.clientHeight)
        if (!grown && value >= el.scrollHeight) {
          grown = true
          requestAnimationFrame(() => (el.scrollHeight += growth))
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
    el.scrollTop = 300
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
    expect(back.scrollTop).toBe(300)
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

describe("useTranscriptViewport width changes", () => {
  function watchedViewport(rect) {
    const callbacks = []
    vi.stubGlobal(
      "ResizeObserver",
      class {
        constructor(callback) {
          callbacks.push(callback)
        }
        observe() {}
        disconnect() {}
      },
    )
    const el = document.createElement("div")
    const paragraph = document.createElement("p")
    el.appendChild(paragraph)
    let width = 800
    Object.defineProperty(el, "clientWidth", { get: () => width })
    Object.defineProperty(el, "scrollHeight", { value: 2000, configurable: true })
    Object.defineProperty(el, "clientHeight", { value: 400, configurable: true })
    el.getBoundingClientRect = () => ({ top: 100, bottom: 500, height: 400 })
    paragraph.getBoundingClientRect = () => ({
      top: rect.top,
      bottom: rect.top + rect.height,
      height: rect.height,
    })
    document.body.appendChild(el)
    return {
      el,
      resize: (next) => {
        width = next
        callbacks.forEach((callback) => callback())
      },
    }
  }

  afterEach(() => vi.unstubAllGlobals())

  it("keeps a reader on the tail when the column is resized", async () => {
    const s = setup()
    const { el, resize } = watchedViewport({ top: 0, height: 100 })
    s.viewport.handlers.onViewportReady(el)
    await settle()
    el.scrollTop = 1500
    resize(500)
    expect(el.scrollTop).toBe(2000)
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

  it("ignores a resize that leaves the width as it was", async () => {
    const s = setup()
    const { el, resize } = watchedViewport({ top: 0, height: 100 })
    s.viewport.handlers.onViewportReady(el)
    await settle()
    el.scrollTop = 1500
    resize(800)
    expect(el.scrollTop).toBe(1500)
    s.wrapper.unmount()
  })
})
