import { flushPromises } from "@vue/test-utils"
import { afterEach, describe, expect, it, vi } from "vitest"

import { createChatHistoryExpander, EMPTY_BATCH } from "./chatHistoryExpand"

describe("the first fill", () => {
  it("is done once by the newest page of a conversation, also when an older one ends", async () => {
    const [owner, idle] = [{}, []]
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
    const page = () =>
      createChatHistoryExpander({
        initialFill,
        canExpand: () => true,
        getViewportEl: () => null,
        scheduleIdle: (callback) => idle.push(callback),
        cancelIdle: (id) => (idle[id - 1] = null),
      })
    const old = page()
    old.startInitialFill()
    generation++
    const current = page()
    current.startInitialFill()
    old.startInitialFill()
    old.dispose()
    for (const callback of idle) callback?.()
    await flushPromises()
    expect(initialFill.prefetch).toHaveBeenCalledTimes(1)
    expect(initialFill.materialize).toHaveBeenCalledTimes(1)
    current.dispose()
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
      autoStep: () => 10,
      captureAnchor: () => null,
      restoreAnchor: () => {},
      scheduleIdle: () => 1,
      cancelIdle: () => {},
      topDistance: () => 500,
      ...extra,
    })
  afterEach(() => {
    viewport.scrollTop = 100
    vi.useRealTimers()
    vi.restoreAllMocks()
  })

  it.each([
    ["the reader went to another conversation", (at) => (at.context = "other")],
    ["the page was left", (at) => at.expander.dispose()],
  ])("ends when %s during a batch, and leaves the view alone", async (_why, happens) => {
    const at = { context: "tab" }
    const [restoreAnchor, scheduleIdle] = [vi.fn(), vi.fn(() => 1)]
    const expand = vi.fn(async () => true)
    const between = vi.fn((next) => next())
    const extra = { getContext: () => at.context, restoreAnchor, scheduleIdle, between }
    at.expander = create({ expand, ...extra })
    at.expander.maybeExpandAtTop(0)
    happens(at)
    await flushPromises()
    expect(expand).toHaveBeenCalledTimes(1)
    expect([scheduleIdle, between].map((call) => call.mock.calls)).toEqual([[], []])
    if (at.context === "other") expect(restoreAnchor).not.toHaveBeenCalled()
    else expect(at.expander.maybeExpandAtTop(0)).toBe(false)
    at.expander.dispose()
  })

  it("calls the reading ahead off for a reader who is at the top before it", async () => {
    const waiting = new Set()
    let last = 0
    const expand = vi.fn(() => {
      viewport.scrollTop = 900
      return true
    })
    const expander = create({
      expand,
      scheduleIdle: () => (waiting.add(++last), last),
      cancelIdle: (id) => waiting.delete(id),
    })
    expander.scheduleIdleExpand()
    expect([...waiting]).toEqual([1])
    expander.maybeExpandAtTop(0)
    expect([...waiting]).toEqual([])
    await flushPromises()
    expect(expand.mock.calls).toEqual([[10, { idle: false }]])
    expect([...waiting]).toEqual([2])
    expander.dispose()
    expect([...waiting]).toEqual([])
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

  it("mounts one batch between two frames, also when the reader scrolls meanwhile", async () => {
    const frames = []
    const expand = vi.fn(() => true)
    const expander = create({ expand, between: (next) => frames.push(next) })
    expander.maybeExpandAtTop(400)
    await flushPromises()
    expect(expander.maybeExpandAtTop(300)).toBe(false)
    await flushPromises()
    expect(expand).toHaveBeenCalledTimes(1)
    frames.shift()()
    await flushPromises()
    expect(expand).toHaveBeenCalledTimes(2)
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
