import { mount } from "@vue/test-utils"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { defineComponent, h, nextTick, ref } from "vue"

import { useDockRest } from "./useDockRest"

let observer
// Each part as [top, bottom, left, right] in px of the screen; `sizes` are their layout widths.
let boxes
let widths
let rest
let shows
let moved
let opens
let wrapper

beforeEach(() => {
  boxes = { area: [0, 734.4, 0, 800], composer: [600, 660, 100, 600], dock: [570, 604, 610, 790] }
  widths = { column: 800, composer: 500 }
  vi.stubGlobal(
    "ResizeObserver",
    class {
      constructor(callback) {
        this.callback = callback
        this.targets = []
        observer = this
      }
      observe(target) {
        this.targets.push(target)
      }
      disconnect() {
        this.targets = []
      }
    },
  )
  vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(function () {
    const [top, bottom, left, right] = boxes[this.dataset.test] ?? [0, 0, 0, 0]
    return { top, bottom, left, right, width: right - left, height: bottom - top }
  })
  vi.spyOn(HTMLElement.prototype, "offsetWidth", "get").mockImplementation(function () {
    return widths[this.dataset.test] ?? 0
  })
})
afterEach(() => {
  wrapper.unmount()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

async function mountTab() {
  shows = ref(true)
  moved = ref("0px")
  opens = false
  const names = ["area", "column", "composer", "dock"]
  const Host = defineComponent({
    setup() {
      const els = Object.fromEntries(names.map((name) => [name, ref(null)]))
      rest = useDockRest(els, { moved, opens: () => opens })
      const part = (name) => h("div", { ref: els[name], "data-test": name })
      return () =>
        h("div", { ref: els.area, "data-test": "area" }, [
          part("column"),
          part("dock"),
          shows.value ? part("composer") : null,
        ])
    },
  })
  wrapper = mount(Host, { attachTo: document.body })
  await nextTick()
}
const dockTo = (left) => {
  boxes.dock = [570, 604, left, 790]
  observer.callback()
}
const columnTo = (width) => {
  widths.column = width
  observer.callback()
}
const stands = () => [rest.style.value?.["--kt-v2-dock-floor"] ?? null, rest.row.value]

describe("where the dock stands", () => {
  it("takes and gives back its row with the width of the chat, never with its own", async () => {
    await mountTab()
    expect(stands()).toEqual([null, false])

    // A number gets wider: the dock is lifted onto the composer and floats there.
    dockTo(599)
    expect(stands()).toEqual(["135px", false])
    // Narrower again, it stays where it is instead of going up and down.
    dockTo(610)
    expect(stands()).toEqual(["135px", false])

    // The user makes the chat narrower.
    dockTo(599)
    columnTo(790)
    expect(stands()).toEqual(["135px", true])
    dockTo(610)
    expect(stands()).toEqual(["135px", true])
    // The composer grows with its text and takes the dock with it.
    boxes.composer = [500, 660, 100, 600]
    observer.callback()
    expect(stands()).toEqual(["235px", true])

    columnTo(800)
    expect(stands()).toEqual([null, false])
  })

  it("takes a row it needs by now when a message is sent or another conversation opens", async () => {
    await mountTab()
    rest.take()
    expect(stands()).toEqual([null, false])
    dockTo(599)
    rest.take()
    expect(stands()).toEqual(["135px", true])
    dockTo(610)
    rest.take()
    expect(stands()).toEqual(["135px", true])
    rest.settle()
    expect(stands()).toEqual([null, false])

    // Moved without a new size, of which no observer tells.
    boxes.dock = [570, 604, 500, 700]
    moved.value = "90px"
    await nextTick()
    expect(stands()).toEqual(["135px", true])
  })

  it("follows its own width while no conversation is there yet, and ends without a composer", async () => {
    await mountTab()
    opens = true
    dockTo(599)
    expect(stands()).toEqual(["135px", true])
    opens = false
    shows.value = false
    await nextTick()
    expect(stands()).toEqual([null, false])
  })

  it("tells layout px under the UI zoom", async () => {
    // At 80% zoom the 600px tab is 480px tall on the screen; the composer reaches 160 of them up.
    boxes = { area: [0, 480, 0, 300], composer: [320, 480, 0, 100], dock: [440, 470, 50, 150] }
    vi.spyOn(HTMLElement.prototype, "offsetHeight", "get").mockImplementation(function () {
      return this.dataset.test === "area" ? 600 : 0
    })
    await mountTab()
    expect(stands()).toEqual(["200px", true])
  })
})
