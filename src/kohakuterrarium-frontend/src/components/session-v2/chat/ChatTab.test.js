/**
 * The Chat tab keeps the transcript's tail clear of the floating dock: it
 * publishes the dock's footprint above the column bottom as
 * `--kt-dock-clearance` while the dock is shown, never in compact mode, and
 * the chat column's transcript pads its tail by it.
 */

import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { computed, defineComponent, h, nextTick, reactive, ref } from "vue"

const density = ref("regular")
vi.mock("@/composables/useDensity", () => ({
  useDensity: () => ({
    isCompact: computed(() => density.value === "compact"),
    isExpansive: computed(() => density.value === "expansive"),
  }),
}))

import ChatColumnSource from "./ChatColumn.vue?raw"
import ChatTab from "./ChatTab.vue"
import ChatTabSource from "./ChatTab.vue?raw"
import { provideSessionCanvas } from "@/components/session-v2/model/canvas/sessionCanvas"
import { createSessionV2, provideSessionV2 } from "@/components/session-v2/model/sessionContext"

const stubs = {
  ChatColumn: { template: "<div data-test='chat-column' />" },
  ConversationRail: { template: "<div />" },
  Dock: { template: "<div data-test='v2-dock' />" },
  WidgetFrame: { template: "<div />" },
  ChannelMembers: { template: "<div />" },
  SideView: { template: "<div />" },
  AddDialog: { template: "<div />" },
}

let observers
let wrapper
beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  density.value = "regular"
  observers = []
  vi.stubGlobal(
    "ResizeObserver",
    class {
      constructor(callback) {
        this.callback = callback
        observers.push(this)
      }
      observe() {}
      disconnect() {}
    },
  )
  // Column host spans 0..800; the dock slot sits 6rem above its bottom and is 38px tall.
  vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(function () {
    if (this.dataset?.test === "v2-dock-slot") return { top: 666, bottom: 704 }
    if (this.dataset?.test === "v2-chat-column-host") return { top: 0, bottom: 800 }
    return { top: 0, bottom: 0 }
  })
})
afterEach(() => {
  wrapper?.unmount()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

let session
function mountTab(extraStubs = {}) {
  const Host = defineComponent({
    setup() {
      session = provideSessionV2(
        createSessionV2({
          instance: ref({ id: "g1", creatures: [], channels: [] }),
          instanceId: ref("g1"),
          chat: reactive({ activeTab: "alice", runningJobs: {}, _historyLoaded: false }),
        }),
      )
      provideSessionCanvas(session, { phone: ref(false) })
      return () => h(ChatTab)
    },
  })
  return mount(Host, { global: { stubs: { ...stubs, ...extraStubs } } })
}

const host = () => wrapper.find("[data-test='v2-chat-column-host']")

describe("ChatTab dock clearance", () => {
  it("publishes the dock footprint while the dock is shown and drops it in compact mode", async () => {
    wrapper = mountTab()
    await nextTick()
    expect(wrapper.find("[data-test='v2-dock']").exists()).toBe(true)
    expect(host().element.style.getPropertyValue("--kt-dock-clearance")).toBe("134px")

    density.value = "compact"
    await nextTick()
    await nextTick()
    expect(wrapper.find("[data-test='v2-dock']").exists()).toBe(false)
    expect(host().element.style.getPropertyValue("--kt-dock-clearance")).toBe("")

    density.value = "regular"
    await nextTick()
    await nextTick()
    expect(host().element.style.getPropertyValue("--kt-dock-clearance")).toBe("134px")
  })

  it("starts without a clearance in compact mode", async () => {
    density.value = "compact"
    wrapper = mountTab()
    await nextTick()
    expect(host().element.style.getPropertyValue("--kt-dock-clearance")).toBe("")
  })

  it("rests the dock on a composer it would cover, unless a widget is open", async () => {
    const columnEmpty = ref(false)
    const composerRight = ref(700)
    const ChatColumn = {
      setup(_, { expose }) {
        const composerColumnEl = ref(null)
        expose({ composerColumnEl, empty: columnEmpty })
        return () => h("div", [h("div", { ref: composerColumnEl, "data-test": "v2-composer" })])
      },
    }
    // Queued messages grew the composer to 192px; the dock slot (x 600..700) sits where the stack's CSS bottom resolves.
    vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(function () {
      const test = this.dataset?.test
      if (test === "v2-composer")
        return { top: 608, bottom: 784, left: 100, right: composerRight.value }
      if (test === "v2-chat-column-host") return { top: 0, bottom: 800, left: 0, right: 800 }
      if (test === "v2-dock-slot") {
        const host = this.closest("[data-test='v2-chat-column-host']")
        const floor = parseFloat(host.style.getPropertyValue("--kt-v2-dock-floor")) || 0
        const bottom = 800 - Math.min(Math.max(96, floor + 8), 800 - 288)
        return { top: bottom - 38, bottom, left: 600, right: 700 }
      }
      return { top: 0, bottom: 0, left: 0, right: 0 }
    })
    const style = (name) => host().element.style.getPropertyValue(name)
    const remeasure = () => observers.forEach((observer) => observer.callback())

    wrapper = mountTab({ ChatColumn })
    await flushPromises()
    expect(style("--kt-v2-dock-floor")).toBe("192px")
    expect(style("--kt-dock-clearance")).toBe("238px")

    // A wide column keeps the centred composer clear of the dock: the dock stays at 6rem.
    composerRight.value = 550
    remeasure()
    await flushPromises()
    expect(style("--kt-v2-dock-floor")).toBe("")
    expect(style("--kt-dock-clearance")).toBe("134px")

    composerRight.value = 700
    remeasure()
    await flushPromises()
    expect(style("--kt-v2-dock-floor")).toBe("192px")
    session.openWidget("plugins")
    await flushPromises()
    expect(style("--kt-v2-dock-floor")).toBe("")

    session.closeWidget()
    await flushPromises()
    expect(style("--kt-v2-dock-floor")).toBe("192px")
    columnEmpty.value = true
    await flushPromises()
    expect(style("--kt-v2-dock-floor")).toBe("")
    expect(style("--kt-dock-clearance")).toBe("134px")

    expect(ChatColumnSource).toMatch(/defineExpose\(\{ composerColumnEl, empty \}\)/)
    expect(ChatTabSource).toMatch(
      /\.kt-v2-dock-stack \{\s*bottom: clamp\(6rem, var\(--kt-v2-dock-floor, 0px\) \+ 0\.5rem, 100% - 18rem\);/,
    )
  })

  it("pads the transcript tail by the dock footprint above the composer", () => {
    const rule =
      ChatColumnSource.match(/:deep\(\.kt-transcript-viewport\)\s*\{([^}]*)\}/)?.[1] || ""
    expect(rule).toMatch(/var\(--kt-dock-clearance, 0px\) - var\(--kt-v2-composer-height, 0px\)/)
    expect(rule).toMatch(/padding-bottom: var\(--kt-v2-tail-clearance\)/)
    expect(rule).toMatch(/scroll-padding-bottom: var\(--kt-v2-tail-clearance\)/)
    expect(ChatColumnSource).toMatch(
      /useBottomFootprint\(columnEl, composerAreaEl, "--kt-v2-composer-height"\)/,
    )
  })
})
