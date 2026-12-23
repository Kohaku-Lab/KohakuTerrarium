import { flushPromises } from "@vue/test-utils"
import { afterEach, describe, expect, it, vi } from "vitest"

import {
  CHAT_AUTO_EXPAND_TOP_PX,
  createChatHistoryExpander,
  EMPTY_BATCH,
  restoreSemanticAnchor,
} from "./chatHistoryExpand"

describe("chat history auto expansion and initial-fill lifecycle", () => {
  it("isolates generation claims from disposal of an older panel", async () => {
    const owner = {}
    let generation = 0
    const initialFill = {
      owner: () => owner,
      generation: () => generation,
      key: () => "root",
      ready: () => true,
      atTail: () => true,
      needsMore: () => true,
      prefetch: vi.fn(async () => ({ cached: true })),
      materialize: vi.fn(() => ({ applied: false })),
      scroll: vi.fn(),
    }
    const old = createExpander({ initialFill })
    old.expander.startInitialFill()
    generation++
    const current = createExpander({ initialFill })
    current.expander.startInitialFill()
    old.expander.startInitialFill()
    old.expander.dispose()
    current.idle.runNext()
    await flushPromises()
    expect(initialFill.prefetch).toHaveBeenCalledTimes(1)
    expect(initialFill.materialize).toHaveBeenCalledTimes(1)
    current.expander.dispose()
  })

  it("resolves semantic identity instead of a connected recycled node", () => {
    const stale = { isConnected: true, getBoundingClientRect: () => ({ top: 500 }) }
    const row = { getAttribute: () => "merged", getBoundingClientRect: () => ({ top: 80 }) }
    const viewport = {
      scrollTop: 10,
      getBoundingClientRect: () => ({ top: 0 }),
      querySelectorAll: () => [row],
    }
    restoreSemanticAnchor(
      () => viewport,
      () => [{ id: "merged", _historyKeys: ["old", "new"] }],
      { element: stale, key: "old", offset: 20 },
    )
    expect(viewport.scrollTop).toBe(70)
  })

  it("passes idle intent separately from interactive expansion", async () => {
    const expand = vi.fn()
    const { idle, expander } = createExpander({ expand })
    expander.scheduleIdleExpand()
    idle.runNext()
    await flushPromises()
    expect(expand).toHaveBeenCalledWith(expect.any(Object), { idle: true })
  })

  function createIdleHarness() {
    const scheduled = []
    const cancelled = new Set()
    return {
      scheduled,
      cancelled,
      scheduleIdle: (callback) => {
        const id = scheduled.length + 1
        scheduled.push({ id, callback })
        return id
      },
      cancelIdle: (id) => cancelled.add(id),
      pendingCount() {
        return scheduled.filter((entry) => !cancelled.has(entry.id)).length
      },
      runNext() {
        const entry = scheduled.find((candidate) => !cancelled.has(candidate.id))
        if (!entry) return false
        scheduled.splice(scheduled.indexOf(entry), 1)
        entry.callback()
        return true
      },
    }
  }

  // A message wrapper whose viewport-relative top is readable and
  // mutable, simulating content prepended above it.
  function createWrapper(top, { connected = true } = {}) {
    const element = {
      isConnected: connected,
      getBoundingClientRect: () => ({ top: element.top, bottom: element.top + 50 }),
    }
    element.top = top
    return element
  }

  function createViewport({ scrollTop = 0, wrappers = [] } = {}) {
    const el = { scrollTop }
    el.getBoundingClientRect = () => ({ top: 0, bottom: 0 })
    el.querySelectorAll = () => wrappers
    return el
  }

  function createExpander(overrides = {}) {
    const idle = overrides.idle || createIdleHarness()
    const expander = createChatHistoryExpander({
      canExpand: () => true,
      expand: vi.fn(),
      getViewportEl: () => createViewport(),
      getContext: () => "tab",
      ...idle,
      ...overrides,
    })
    return { idle, expander }
  }

  it("expands one step at the top and compensates the reading position", async () => {
    const wrapper = createWrapper(100)
    const el = createViewport({ scrollTop: 10, wrappers: [wrapper] })
    const expand = vi.fn(() => {
      // Prepending content pushes the anchor message down.
      wrapper.top = 300
    })
    const { expander } = createExpander({ expand, getViewportEl: () => el })

    expect(expander.maybeExpandAtTop(10)).toBe(true)
    await flushPromises()

    expect(expand).toHaveBeenCalledOnce()
    expect(el.scrollTop).toBe(210)
  })

  it("does not double-compensate when the browser already restored the position", async () => {
    const wrapper = createWrapper(100)
    const el = createViewport({ scrollTop: 10, wrappers: [wrapper] })
    // Native scroll anchoring keeps the anchor visually stable while the
    // content above it grows; the anchor delta must then read zero and
    // scrollTop must not be shifted a second time.
    const expand = vi.fn()
    const { expander } = createExpander({ expand, getViewportEl: () => el })

    expander.maybeExpandAtTop(10)
    await flushPromises()

    expect(el.scrollTop).toBe(10)
  })

  it("asks for the next batch itself when one added nothing the reader can see", async () => {
    const el = createViewport({ scrollTop: 0 })
    const messages = [{ id: "m1" }]
    let pages = 3
    const expand = vi.fn(() => {
      pages -= 1
      // Only the last page holds a row that renders.
      if (pages > 0) return EMPTY_BATCH
      messages.unshift({ id: "m0" })
      return true
    })
    const { expander } = createExpander({
      expand,
      canExpand: () => pages > 0,
      getViewportEl: () => el,
      getMessages: () => messages,
    })

    expect(expander.maybeExpandAtTop(0)).toBe(true)
    await flushPromises()

    expect(expand).toHaveBeenCalledTimes(3)
    expect(messages).toHaveLength(2)
  })

  it("stops re-asking after a bounded run of batches that add nothing", async () => {
    const el = createViewport({ scrollTop: 0 })
    const expand = vi.fn(() => EMPTY_BATCH)
    const { expander } = createExpander({ expand, getViewportEl: () => el, getMessages: () => [] })

    expander.maybeExpandAtTop(0)
    await flushPromises()

    expect(expand).toHaveBeenCalledTimes(9)
  })

  it("does not re-ask after a refused expansion or one that added rows", async () => {
    const el = createViewport({ scrollTop: 0 })
    for (const outcome of [false, true]) {
      const expand = vi.fn(() => outcome)
      const { expander } = createExpander({ expand, getViewportEl: () => el })

      expander.maybeExpandAtTop(0)
      await flushPromises()

      expect(expand).toHaveBeenCalledOnce()
    }
  })

  it("still expands exactly at the threshold", () => {
    const expand = vi.fn()
    const { expander } = createExpander({ expand })

    expect(expander.maybeExpandAtTop(CHAT_AUTO_EXPAND_TOP_PX)).toBe(true)
    expect(expand).toHaveBeenCalledOnce()
  })

  it("does not expand while the viewport is away from the top", () => {
    const expand = vi.fn()
    const { expander } = createExpander({ expand })

    expect(expander.maybeExpandAtTop(CHAT_AUTO_EXPAND_TOP_PX + 1)).toBe(false)
    expect(expand).not.toHaveBeenCalled()
  })

  it("does not expand when the window has nothing earlier to show", () => {
    const expand = vi.fn()
    const { expander } = createExpander({ expand, canExpand: () => false })

    expect(expander.maybeExpandAtTop(0)).toBe(false)
    expect(expand).not.toHaveBeenCalled()
  })

  it("does not stack expansions while one is in flight", () => {
    const expand = vi.fn()
    const { expander } = createExpander({ expand })

    expect(expander.maybeExpandAtTop(0)).toBe(true)
    expect(expander.maybeExpandAtTop(0)).toBe(false)
    expect(expand).toHaveBeenCalledOnce()
  })

  it("pre-mounts one idle lookahead and never chains further", async () => {
    const expand = vi.fn()
    const { idle, expander } = createExpander({ expand })

    expander.maybeExpandAtTop(0)
    await flushPromises()
    expect(idle.scheduled).toHaveLength(1)

    expect(idle.runNext()).toBe(true)
    await flushPromises()
    expect(expand).toHaveBeenCalledTimes(2)
    // runNext consumes the fired entry; a chained schedule would push a
    // new one, so an empty list proves the lookahead never chains.
    expect(idle.scheduled).toHaveLength(0)
  })

  it("drops a pending idle lookahead once the window has nothing earlier", async () => {
    let expandable = true
    const expand = vi.fn()
    const { idle, expander } = createExpander({ expand, canExpand: () => expandable })

    expander.maybeExpandAtTop(0)
    await flushPromises()
    expandable = false

    expect(idle.runNext()).toBe(true)
    await flushPromises()
    expect(expand).toHaveBeenCalledOnce()
  })

  it("cancels a pending idle lookahead on demand", async () => {
    const expand = vi.fn()
    const { idle, expander } = createExpander({ expand })

    expander.maybeExpandAtTop(0)
    await flushPromises()
    expect(idle.scheduled).toHaveLength(1)

    expander.cancelIdleExpand()
    expect(idle.cancelled).toContain(idle.scheduled[0].id)
    expect(idle.runNext()).toBe(false)
    await flushPromises()
    expect(expand).toHaveBeenCalledOnce()
  })

  it("skips the scroll compensation when the scope changed mid-expansion", async () => {
    const wrapper = createWrapper(100)
    const el = createViewport({ scrollTop: 10, wrappers: [wrapper] })
    let context = "tab"
    const expand = vi.fn(() => {
      wrapper.top = 300
      context = "other-tab"
    })
    const { expander } = createExpander({
      expand,
      getViewportEl: () => el,
      getContext: () => context,
    })

    expander.maybeExpandAtTop(0)
    await flushPromises()

    expect(expand).toHaveBeenCalledOnce()
    expect(el.scrollTop).toBe(10)
  })

  it("ignores a detached anchor element", async () => {
    const wrapper = createWrapper(100, { connected: false })
    const el = createViewport({ scrollTop: 10, wrappers: [wrapper] })
    const expand = vi.fn(() => {
      wrapper.top = 300
    })
    const { expander } = createExpander({ expand, getViewportEl: () => el })

    expander.maybeExpandAtTop(0)
    await flushPromises()

    expect(el.scrollTop).toBe(10)
  })

  it("supersedes a stale lookahead when a new scroll-triggered expansion starts", async () => {
    const expand = vi.fn()
    const { idle, expander } = createExpander({ expand })

    expander.maybeExpandAtTop(0)
    await flushPromises()
    expect(idle.pendingCount()).toBe(1)

    // The user reaches the top again before the lookahead fires. The
    // stale handle must be cancelled, not left to fire an extra
    // expansion on top of the fresh one.
    expect(expander.maybeExpandAtTop(0)).toBe(true)
    expect(idle.cancelled).toContain(idle.scheduled[0].id)
    await flushPromises()

    expect(expand).toHaveBeenCalledTimes(2)
    expect(idle.pendingCount()).toBe(1)

    // The replacement lookahead fires once and never chains.
    expect(idle.runNext()).toBe(true)
    await flushPromises()
    expect(expand).toHaveBeenCalledTimes(3)
    expect(idle.pendingCount()).toBe(0)
  })

  it("does not rearm idle work for a new scope after a mid-expansion switch", async () => {
    let context = "tab-a"
    const expand = vi.fn()
    const { idle, expander } = createExpander({ expand, getContext: () => context })

    expander.maybeExpandAtTop(0)
    // Scope flips while the expansion is still awaiting its DOM commit.
    context = "tab-b"
    await flushPromises()

    expect(expand).toHaveBeenCalledOnce()
    expect(idle.scheduled).toHaveLength(0)
  })

  it("does not rearm or expand anything after dispose", async () => {
    const expand = vi.fn()
    const { idle, expander } = createExpander({ expand })

    expander.maybeExpandAtTop(0)
    // Unmount lands while the expansion is still in flight, so the
    // continuation (not just a pending handle) must be fenced off.
    expander.dispose()
    await flushPromises()

    expect(expand).toHaveBeenCalledOnce()
    expect(idle.scheduled).toHaveLength(0)
    expect(expander.maybeExpandAtTop(0)).toBe(false)
    expect(expander.scheduleIdleExpand()).toBeUndefined()
    expect(idle.scheduled).toHaveLength(0)
  })

  it("warns instead of rejecting when the expand callback throws", async () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {})
    const expand = vi.fn(() => {
      throw new Error("boom")
    })
    const { expander } = createExpander({ expand })

    expect(expander.maybeExpandAtTop(0)).toBe(true)
    await flushPromises()

    expect(warn).toHaveBeenCalledOnce()
    expect(expander.maybeExpandAtTop(0)).toBe(true)
    warn.mockRestore()
  })
})

describe("required part of the initial fill", () => {
  function fillWith({ required, needsMore = () => false, prefetch }) {
    const idle = []
    const initialFill = {
      owner: () => fillWith,
      generation: () => required,
      key: () => "root",
      ready: () => true,
      atTail: () => true,
      required,
      needsMore,
      prefetch,
      materialize: vi.fn(() => ({ applied: true })),
      scroll: vi.fn(),
    }
    const expander = createChatHistoryExpander({
      initialFill,
      canExpand: () => true,
      getViewportEl: () => ({ scrollTop: 0 }),
      scheduleIdle: (callback) => idle.push(callback),
      cancelIdle: (id) => (idle[id - 1] = null),
    })
    const run = async () => {
      while (idle.length) {
        idle.shift()?.()
        await flushPromises()
      }
    }
    return { expander, initialFill, run }
  }

  it("has no page limit and is completed by a later call", async () => {
    let missing = 6
    const prefetch = vi.fn(async () => ({ cached: true }))
    const { expander, initialFill, run } = fillWith({ required: () => missing > 0, prefetch })
    initialFill.materialize.mockImplementation(() => ({ applied: !!(missing -= 1) || true }))
    expander.startInitialFill()
    await run()
    expect(prefetch).toHaveBeenCalledTimes(6)
    expander.startInitialFill()
    await run()
    expect(prefetch).toHaveBeenCalledTimes(6)
    missing = 2
    expander.startInitialFill()
    await run()
    expect(prefetch).toHaveBeenCalledTimes(8)
    expander.dispose()
  })

  it("goes on after a cancel although the cancelled read is still running", async () => {
    let missing = 1
    let release
    const prefetch = vi
      .fn(async () => ({ cached: true }))
      .mockImplementationOnce(() => new Promise((resolve) => (release = resolve)))
    const { expander, initialFill, run } = fillWith({ required: () => missing > 0, prefetch })
    initialFill.materialize.mockImplementation(() => {
      missing = 0
      return { applied: true }
    })
    expander.startInitialFill()
    await run()
    expander.cancelInitialFill()
    expander.startInitialFill()
    release({ cached: true })
    await flushPromises()
    expect(initialFill.materialize).not.toHaveBeenCalled()
    await run()
    expect(initialFill.materialize).toHaveBeenCalledTimes(1)
    expander.dispose()
  })
})

describe("continuous expansion", () => {
  const viewport = { scrollTop: 100 }
  const create = (extra) =>
    createChatHistoryExpander({
      canExpand: () => true,
      getViewportEl: () => viewport,
      captureAnchor: () => null,
      restoreAnchor: () => {},
      scheduleIdle: () => 1,
      cancelIdle: () => {},
      topDistance: () => 500,
      continuous: true,
      ...extra,
    })
  afterEach(() => {
    viewport.scrollTop = 100
    vi.useRealTimers()
    vi.restoreAllMocks()
  })

  it("goes on past any number of batches until the reader is far from the top", async () => {
    const expand = vi.fn(() => {
      if (expand.mock.calls.length === 12) viewport.scrollTop = 900
      return expand.mock.calls.length % 2 ? EMPTY_BATCH : true
    })
    const expander = create({ expand })
    expect(expander.maybeExpandAtTop(501)).toBe(false)
    expect(expander.maybeExpandAtTop(500)).toBe(true)
    await vi.waitFor(() => expect(expand).toHaveBeenCalledTimes(12))
    await flushPromises()
    expect(expand).toHaveBeenCalledTimes(12)
    expander.dispose()
  })

  it("loads for a reader who reached the top while a page was being read ahead", async () => {
    let runIdle
    let readAhead
    const expand = vi.fn((step, { idle }) => {
      if (idle) return new Promise((resolve) => (readAhead = () => resolve(false)))
      viewport.scrollTop = 900
      return true
    })
    const expander = create({ expand, scheduleIdle: (callback) => ((runIdle = callback), 1) })
    viewport.scrollTop = 900
    expander.scheduleIdleExpand()
    runIdle()
    viewport.scrollTop = 0
    // The last scroll event of the gesture; at the very top no other follows.
    expect(expander.maybeExpandAtTop(0)).toBe(false)
    readAhead()
    await flushPromises()
    expect(expand.mock.calls.map(([, { idle }]) => idle)).toEqual([true, false])
    expander.dispose()
  })

  it("asks again a few times, with a pause, for a batch the history refused", async () => {
    vi.useFakeTimers()
    const expand = vi.fn(() => false)
    const expander = create({ expand })
    expander.maybeExpandAtTop(0)
    await vi.advanceTimersByTimeAsync(100)
    expect(expand).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(60000)
    expect(expand).toHaveBeenCalledTimes(6)
    expander.dispose()
  })

  it("reports busy and errors only for a load the reader waits for", async () => {
    vi.spyOn(console, "warn").mockImplementation(() => {})
    const seen = []
    let runIdle
    const expander = create({
      expand: vi.fn(async () => {
        throw new Error("offline")
      }),
      onBusy: (busy) => seen.push(busy),
      onError: (error) => seen.push(error.message),
      scheduleIdle: (callback) => ((runIdle = callback), 1),
    })
    viewport.scrollTop = 900
    expander.scheduleIdleExpand()
    runIdle()
    await flushPromises()
    expect(seen).toEqual([])
    expander.maybeExpandAtTop(0)
    await flushPromises()
    expect(seen).toEqual([true, "offline", false])
    expander.dispose()
  })
})
