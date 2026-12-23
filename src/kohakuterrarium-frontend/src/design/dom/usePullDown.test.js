import { mount } from "@vue/test-utils"
import { describe, expect, it, vi } from "vitest"
import { nextTick, ref } from "vue"

import { PULL, usePullDown } from "./usePullDown"

async function setUp(refresh = vi.fn(async () => {})) {
  let pull
  const w = mount({
    setup() {
      const scroller = ref(null)
      pull = usePullDown(scroller, refresh)
      return { scroller }
    },
    template: "<div ref='scroller' />",
  })
  await nextTick()
  const el = w.element
  const send = (type, points, cancelable = true) => {
    const event = new Event(type, { bubbles: true, cancelable })
    event.touches = points.map(([clientX, clientY]) => ({ clientX, clientY }))
    el.dispatchEvent(event)
    return event
  }
  return { w, el, pull, refresh, send }
}
const FAR = PULL * 2 + 10

describe("usePullDown", () => {
  it("reads again after a long pull at the top, and stays down until that is done", async () => {
    let done
    const { pull, refresh, send } = await setUp(
      vi.fn(() => new Promise((resolve) => (done = resolve))),
    )
    send("touchstart", [[100, 100]])
    expect(send("touchmove", [[102, 130]]).defaultPrevented).toBe(true)
    expect(pull.pulled.value).toBe(15)
    send("touchmove", [[102, 100 + FAR]])
    send("touchend", [])
    expect(refresh).toHaveBeenCalledTimes(1)
    expect([pull.busy.value, pull.pulled.value]).toEqual([true, PULL])
    send("touchstart", [[100, 100]])
    send("touchmove", [[100, 100 + FAR]])
    send("touchend", [])
    expect(refresh).toHaveBeenCalledTimes(1)
    done()
    await vi.waitFor(() => expect(pull.busy.value).toBe(false))
    expect(pull.pulled.value).toBe(0)
  })

  it("pulls as well when the browser does not let the moves be stopped", async () => {
    const { el, pull, refresh, send } = await setUp()
    send("touchstart", [[100, 100]], false)
    send("touchmove", [[100, 108]], false)
    send("touchmove", [[100, 100 + FAR]], false)
    expect(pull.pulled.value).toBe(FAR / 2)
    // The finger turned back and the browser scrolled the list with it.
    el.scrollTop = 5
    send("touchmove", [[100, 90]], false)
    expect(pull.pulled.value).toBe(0)
    send("touchend", [], false)
    expect(refresh).not.toHaveBeenCalled()
    el.scrollTop = 0
    send("touchstart", [[100, 100]], false)
    send("touchmove", [[100, 100 + FAR]], false)
    send("touchend", [], false)
    expect(refresh).toHaveBeenCalledTimes(1)
  })

  it("goes back up after a short pull, a cancelled one, and one taken back", async () => {
    const { pull, refresh, send } = await setUp()
    for (const [moves, end] of [
      [[130], "touchend"],
      [[100 + FAR], "touchcancel"],
      [[100 + FAR, 110], "touchend"],
    ]) {
      send("touchstart", [[100, 100]])
      for (const y of moves) send("touchmove", [[100, y]])
      send(end, [])
      expect(pull.pulled.value).toBe(0)
    }
    expect(refresh).not.toHaveBeenCalled()
  })

  it("leaves every other move to the browser", async () => {
    const { el, pull, refresh, send } = await setUp()
    const swipe = (points, move) => {
      send("touchstart", points)
      const event = send("touchmove", move)
      send("touchmove", [[100, 100 + FAR]])
      send("touchend", [])
      return event.defaultPrevented
    }
    expect(swipe([[100, 100]], [[100, 60]])).toBe(false)
    expect(swipe([[100, 100]], [[140, 120]])).toBe(false)
    expect(
      swipe(
        [
          [100, 100],
          [200, 100],
        ],
        [[100, 160]],
      ),
    ).toBe(false)
    el.scrollTop = 40
    expect(swipe([[100, 100]], [[100, 160]])).toBe(false)
    expect(pull.pulled.value).toBe(0)
    expect(refresh).not.toHaveBeenCalled()
  })
})
