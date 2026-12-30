/**
 * The dock of the Chat tab stands beside the reading column or, without a
 * margin there, on the composer in a row of its own; never in compact mode.
 */

import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { computed, defineComponent, h, reactive, ref } from "vue"

const density = ref("regular")
vi.mock("@/platform/device/useDensity", () => ({
  useDensity: () => ({
    isCompact: computed(() => density.value === "compact"),
    isExpansive: computed(() => density.value === "expansive"),
  }),
}))

import ChatColumnSource from "@/features/session/chat/ChatColumn.vue?raw"
import ChatTab from "./ChatTab.vue"
import ChatTabSource from "./ChatTab.vue?raw"
import { provideSessionCanvas } from "@/features/session/model/canvas/sessionCanvas"
import { createSessionV2, provideSessionV2 } from "@/features/session/model/sessionContext"
import { _resetUIPrefsForTests } from "@/platform/prefs/uiPrefs"

const stubs = {
  ChatColumn: { template: "<div data-test='chat-column' />" },
  ConversationRail: { template: "<div />" },
  Dock: { template: "<div data-test='v2-dock' />" },
  WidgetFrame: { template: "<div />" },
  MembersPanel: { template: "<div />" },
  SideView: { template: "<div />" },
  AddDialog: { template: "<div />" },
}

let observers
let wrapper
beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  _resetUIPrefsForTests()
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
  return mount(Host, { attachTo: document.body, global: { stubs: { ...stubs, ...extraStubs } } })
}

const column = () => wrapper.find("[data-test='v2-chat-column-host']")

describe("the dock of the chat tab", () => {
  it("rests on a composer it would cover, in a row free of messages", async () => {
    const columnEmpty = ref(false)
    const composerRight = ref(700)
    const dockLeft = ref(600)
    let send
    const ChatColumn = {
      emits: ["sent"],
      setup(_, { expose, emit }) {
        send = () => emit("sent")
        const composerColumnEl = ref(null)
        expose({ composerColumnEl, empty: columnEmpty })
        return () => h("div", [h("div", { ref: composerColumnEl, "data-test": "v2-composer" })])
      },
    }
    // The composer is as wide as the chat lets it.
    vi.spyOn(HTMLElement.prototype, "offsetWidth", "get").mockImplementation(function () {
      return this.dataset?.test === "v2-composer" ? composerRight.value - 100 : 0
    })
    // Queued messages grew the composer to 192px; the dock spans x 600..700.
    vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(function () {
      const test = this.dataset?.test
      if (test === "v2-composer")
        return { top: 608, bottom: 784, left: 100, right: composerRight.value }
      if (test === "v2-chat-area") return { top: 0, bottom: 800, left: 0, right: 800 }
      if (test === "v2-dock-slot")
        return { top: 570, bottom: 604, left: dockLeft.value, right: 700 }
      return { top: 0, bottom: 0, left: 0, right: 0 }
    })
    const stack = () => wrapper.find("[data-test='v2-dock-stack']").element
    const floor = () => stack().style.getPropertyValue("--kt-v2-dock-floor")
    const row = () => column().classes().includes("kt-v2-dock-row")
    const remeasure = async () => {
      observers.forEach((observer) => observer.callback())
      await flushPromises()
    }

    wrapper = mountTab({ ChatColumn })
    await flushPromises()
    expect([floor(), row()]).toEqual(["192px", true])

    // A wide column has a margin beside the composer: the dock stands there and takes no row.
    composerRight.value = 550
    await remeasure()
    expect([floor(), row()]).toEqual(["", false])

    // A dock that gets wider while somebody reads floats; its row comes with their next message.
    session.chat._historyLoaded = true
    await flushPromises()
    dockLeft.value = 500
    await remeasure()
    expect([floor(), row()]).toEqual(["192px", false])
    send()
    await flushPromises()
    expect([floor(), row()]).toEqual(["192px", true])
    dockLeft.value = 600

    // An open widget keeps the dock where it is.
    composerRight.value = 700
    await remeasure()
    session.openWidget("plugins")
    await flushPromises()
    expect([floor(), row()]).toEqual(["192px", true])
    session.closeWidget()

    columnEmpty.value = true
    await flushPromises()
    expect([floor(), row()]).toEqual(["", false])
    columnEmpty.value = false
    density.value = "compact"
    await flushPromises()
    expect(wrapper.find("[data-test='v2-dock']").exists()).toBe(false)
    expect(row()).toBe(false)
  })

  it("has its row above the composer and not in the transcript", () => {
    expect(ChatColumnSource).toMatch(/padding-top: var\(--kt-v2-dock-row, 0\.5rem\)/)
    expect(ChatColumnSource).toMatch(/kt-v2-composer-pad px-4 pb-4/)
    expect(ChatTabSource).toMatch(/bottom: calc\(var\(--kt-v2-dock-floor, 5\.75rem\) \+ 0\.25rem\)/)
    expect(ChatColumnSource).toMatch(/defineExpose\(\{ composerColumnEl, empty \}\)/)
  })
})
