import { mount } from "@vue/test-utils"
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import { computed, defineComponent, h, reactive, ref } from "vue"

import { createRowsAround } from "./rowsAround"
import { useTranscriptViewport } from "./useTranscriptViewport"

const ROW = 100
const VIEW = 400
const rows = (el) => [...el.firstElementChild.children]
const count = (el) => el.firstElementChild.childElementCount
const box = (top, height) => ({ top, height, bottom: top + height, left: 0, width: 300 })

/** Rows of 100 px one under the other, the last one `data-more` px taller, in a view that shows four. */
function layOut(el) {
  let top = 0
  const height = () => count(el) * ROW + Number(el.dataset.more || 0)
  const max = () => Math.max(0, height() - VIEW)
  Object.defineProperties(el, {
    clientHeight: { get: () => VIEW },
    clientWidth: { get: () => 300 },
    scrollHeight: { get: height },
    scrollTop: { get: () => Math.min(top, max()), set: (to) => (top = Math.max(0, to)) },
  })
  el.getBoundingClientRect = () => box(0, VIEW)
  el.firstElementChild.getBoundingClientRect = () => box(-el.scrollTop, count(el) * ROW)
}

beforeEach(() => {
  vi.useFakeTimers({
    toFake: [
      "setTimeout",
      "clearTimeout",
      "requestAnimationFrame",
      "cancelAnimationFrame",
      "performance",
    ],
  })
  vi.stubGlobal("requestIdleCallback", (work) => setTimeout(work, 10))
  vi.stubGlobal("cancelIdleCallback", (id) => clearTimeout(id))
  vi.stubGlobal("CSS", { escape: String })
  vi.spyOn(window, "getComputedStyle").mockReturnValue({ display: "block" })
  vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(function () {
    const view = this.dataset.place && this.closest(".view")
    return view ? box(this.dataset.place * ROW - view.scrollTop, ROW) : box(0, 0)
  })
  Element.prototype.scrollIntoView = function () {
    this.closest(".view").scrollTop = this.dataset.place * ROW
  }
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  delete Element.prototype.scrollIntoView
})

/** 500 messages in a view, and what a reader does there. */
function open({ fewRows = false } = {}) {
  const message = (i) => ({ id: `m${i}`, role: i % 2 ? "assistant" : "user", content: `m ${i}` })
  const all = Array.from({ length: 500 }, (_, i) => message(i))
  const chat = reactive({
    messagesByTab: { long: all, short: [message(0)] },
    processingByTab: {},
    historyPageByTab: { long: { historyId: "h" }, short: { historyId: "s" } },
    _instanceGeneration: 1,
    _controllerForTab: () => null,
    historyHoldsNewestTurn: () => true,
  })
  const tab = ref("long")
  let viewport
  const wrapper = mount(
    defineComponent({
      setup() {
        viewport = useTranscriptViewport({
          chat,
          tabKey: computed(() => tab.value),
          instanceId: ref("i1"),
          fewRows,
        })
        return () =>
          h("div", { class: "view" }, [
            h(
              "div",
              viewport.windowMessages.value.map(({ id }, place) =>
                h("p", {
                  key: id,
                  "data-message-key": id,
                  "data-message-id": id,
                  "data-place": place,
                }),
              ),
            ),
          ])
      },
    }),
    { attachTo: document.body },
  )
  const el = wrapper.element
  layOut(el)
  viewport.handlers.onViewportReady(el)
  const pass = (ms = 3000) => vi.advanceTimersByTimeAsync(ms)
  const inView = () =>
    rows(el).find((row) => row.getBoundingClientRect().bottom > 0)?.dataset.messageKey
  const mounted = () => rows(el).map((row) => Number(row.dataset.messageKey.slice(1)))
  async function scroll(by, times, { byLayout = false } = {}) {
    for (let i = 0; i < times; i += 1) {
      if (by < 0 && !byLayout) viewport.handlers.onWheel({ deltaY: by })
      el.scrollTop += by
      viewport.handlers.onScroll()
      await pass(40)
    }
  }
  return { chat, el, inView, message, mounted, pass, scroll, tab, viewport, wrapper }
}

it("keeps a reader far up at their row, with only the rows around it, and leads to every other one", async () => {
  const { chat, el, inView, message, mounted, pass, scroll, tab, viewport, wrapper } = open()
  await pass()
  expect(mounted().at(-1)).toBe(499)

  await scroll(-900, 40)
  await pass()
  const row = inView()
  expect(Number(row.slice(1))).toBeLessThan(250)
  // The end left the page while the reader rests, and nothing moved.
  expect(mounted().at(-1)).toBeLessThan(450)
  expect(rows(el).length).toBeLessThan(300)

  tab.value = "short"
  await pass()
  tab.value = "long"
  await pass(1)
  expect(inView()).toBe(row)
  expect(rows(el).length).toBeLessThan(60)

  chat.messagesByTab.long.push(message(500))
  await pass()
  expect(inView()).toBe(row)

  // The rows below follow the reader without a gap.
  await scroll(300, 20)
  expect(Number(inView().slice(1))).toBe(Number(row.slice(1)) + 60)
  expect(mounted()).toEqual(mounted().map((_, i) => mounted()[0] + i))

  // A message below what is mounted, one above it, and the newest.
  for (const id of ["m480", "m20"]) {
    await viewport.scrollToMessage(id)
    await pass(1)
    expect(inView()).toBe(id)
  }
  viewport.followAfterSend()
  await pass()
  expect(mounted().at(-1)).toBe(500)
  expect(viewport.isNearBottom.value).toBe(true)
  expect(el.scrollTop).toBe(el.scrollHeight - VIEW)

  // Who rests a little above the end gets no endless page from those who go on writing.
  await scroll(-900, 1)
  await pass()
  const resting = inView()
  for (let i = 501; i < 1100; i += 1) {
    chat.messagesByTab.long.push(message(i))
    if (i % 25 === 0) await pass(1000)
  }
  await pass()
  expect(inView()).toBe(resting)
  expect(rows(el).length).toBeLessThan(350)
  await scroll(300, 20)
  expect(Number(inView().slice(1))).toBe(Number(resting.slice(1)) + 60)
  wrapper.unmount()
})

it("glides to a message nearby and is at one far away at once", async () => {
  const { el, inView, pass, scroll, viewport, wrapper } = open()
  await pass()
  await scroll(-900, 5)
  await pass()
  const jump = Element.prototype.scrollIntoView
  Element.prototype.scrollIntoView = function ({ behavior }) {
    if (behavior === "smooth") setTimeout(() => jump.call(this), 1000)
    else jump.call(this)
  }
  const from = Number(inView().slice(1))
  for (const [away, before] of [
    [6, from],
    [40, from - 46],
  ]) {
    const id = `m${Number(inView().slice(1)) - away}`
    expect(el.querySelector(`[data-message-id="${id}"]`)).toBeTruthy()
    const going = viewport.scrollToMessage(id, { behavior: "smooth" })
    await pass(1)
    expect(inView()).toBe(`m${before}`)
    await pass()
    await going
    expect(inView()).toBe(id)
  }
  wrapper.unmount()
})

it("takes rows far below away while the reader still scrolls up, and moves nothing", async () => {
  const { el, inView, mounted, pass, scroll, wrapper } = open()
  await pass()
  const place = Number(inView().slice(1))
  for (let i = 1; i <= 40; i += 1) {
    await scroll(-900, 1)
    expect(Number(inView().slice(1))).toBe(place - 9 * i)
  }
  expect(rows(el).length).toBeLessThan(180)
  expect(mounted()).toEqual(mounted().map((_, i) => mounted()[0] + i))

  // What was chosen far below stays.
  const chosen = el.querySelector(`[data-message-id="m${mounted().at(-1)}"]`)
  vi.spyOn(document, "getSelection").mockReturnValue({
    isCollapsed: false,
    anchorNode: chosen,
    focusNode: chosen,
  })
  await scroll(-900, 5)
  expect(chosen.isConnected).toBe(true)
  wrapper.unmount()
})

it("takes far rows away a few in each frame, and stops when the reader goes on", async () => {
  const { el, inView, pass, scroll, wrapper } = open()
  await pass()
  await scroll(-900, 40)
  await scroll(900, 30)
  const row = inView()
  const before = rows(el).length
  const steps = []
  /** One frame after the other until `done`, noting how many rows each took away. */
  async function frames(done) {
    for (let i = 0; i < 150 && !done(); i += 1) {
      const had = rows(el).length
      await pass(16)
      steps.push(had - rows(el).length)
    }
  }
  await frames(() => rows(el).length < before - 20)
  expect(inView()).toBe(row)

  await scroll(-10, 1)
  const [left, now] = [rows(el).length, inView()]
  await pass(300)
  expect(rows(el).length).toBeGreaterThanOrEqual(left)

  await frames(() => false)
  expect(rows(el).length).toBeLessThan(left - 20)
  expect(Math.max(...steps)).toBeLessThanOrEqual(24)
  expect(inView()).toBe(now)
  wrapper.unmount()
})

it("goes on following when the newest rows are replaced by their stored ones", async () => {
  const { chat, el, message, mounted, pass, scroll, wrapper } = open()
  await pass()
  // The new rows stand at a guessed height first, so the browser moves the view up.
  chat.messagesByTab.long.splice(-2, 2, message(500), message(501))
  await nextTick()
  await scroll(-300, 1, { byLayout: true })
  chat.messagesByTab.long.push(message(502))
  await pass()
  expect(mounted().at(-1)).toBe(502)
  expect(el.scrollTop + el.clientHeight).toBe(el.scrollHeight)
  wrapper.unmount()
})

it("follows a reader who came to the end that was drawn, whatever was written since", async () => {
  const draws = []
  vi.stubGlobal(
    "ResizeObserver",
    class {
      constructor(drawn) {
        this.drawn = drawn
      }
      observe() {
        draws.push(this.drawn)
      }
      disconnect() {}
    },
  )
  const { el, pass, scroll, viewport, wrapper } = open()
  await pass()
  await scroll(-300, 1)
  expect(viewport.isNearBottom.value).toBe(false)
  draws.forEach((drawn) => drawn())
  const end = el.scrollHeight - VIEW
  el.dataset.more = 300
  viewport.handlers.onWheel({ deltaY: 5000 })
  el.scrollTop = end
  viewport.handlers.onScroll()
  await pass(100)
  expect(viewport.isNearBottom.value).toBe(true)
  expect(el.scrollTop).toBe(el.scrollHeight - VIEW)
  wrapper.unmount()
})

it("keeps few rows ready in one of many views, and has the others when they are read", async () => {
  const { chat, el, inView, message, mounted, pass, scroll, wrapper } = open({ fewRows: true })
  await pass()
  for (let i = 500; i < 700; i += 1) {
    chat.messagesByTab.long.push(message(i))
    if (i % 25 === 0) await pass(1000)
  }
  await pass()
  expect(mounted().at(-1)).toBe(699)
  expect(rows(el).length).toBeLessThan(60)

  const from = Number(inView().slice(1))
  await scroll(-300, 60)
  await pass()
  expect(Number(inView().slice(1))).toBe(from - 180)
  expect(mounted()).toEqual(mounted().map((_, i) => mounted()[0] + i))
  expect(rows(el).length).toBeLessThan(100)
  wrapper.unmount()
})

it("stops with the timer function of the browser while rows below still wait", () => {
  const el = document.createElement("div")
  el.className = "view"
  el.innerHTML = `<div>${Array.from({ length: 30 }, (_, i) => `<p data-message-key="m${i}" data-place="${i}"></p>`).join("")}</div>`
  document.body.append(el)
  layOut(el)
  let waits = false
  const around = createRowsAround({
    messages: ref(
      Array.from({ length: 300 }, (_, i) => ({ id: `m${i}`, role: "user", content: "a" })),
    ),
    rows: { showRows() {}, windowStart: ref(0), windowEnd: ref(30) },
    view: () => el,
    end: () => 3000,
    ahead: () => 800,
    slow: () => false,
    moved() {},
    idle: {
      run: () => (waits = true),
      stop() {
        if (this !== undefined) throw new TypeError("Illegal invocation")
        waits = false
      },
    },
  })
  around.follow()
  expect(waits).toBe(true)
  around.stop()
  expect(waits).toBe(false)
  el.remove()
})
