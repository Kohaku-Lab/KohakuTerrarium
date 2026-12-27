import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { defineComponent, h, nextTick } from "vue"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import AgentInspectorTab from "./AgentInspectorTab.vue"
import { injectViewOwner } from "@/features/chat/widgets/view/views"
import { useChatStore } from "@/features/chat/store/chat"
import { sessionAPI } from "@/platform/api/api"
import { useInstancesStore } from "@/state/sessions/instances"
import { useSessionDetailStore } from "@/state/sessions/saved/sessionDetail"

beforeEach(() => {
  const storage = new Map()
  vi.stubGlobal("localStorage", {
    getItem: (k) => (storage.has(k) ? storage.get(k) : null),
    setItem: (k, v) => storage.set(k, String(v)),
    removeItem: (k) => storage.delete(k),
  })
  setActivePinia(createPinia())
})

afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
})

/** An inspector of a session whose record has one turn more each time it is read. */
async function mountInspector() {
  const instances = useInstancesStore()
  instances.list = [{ id: "g1", session_id: "g1", creatures: [] }]
  let turns = 0
  vi.spyOn(sessionAPI, "getHistoryIndex").mockResolvedValue({ meta: {}, targets: ["root"] })
  vi.spyOn(sessionAPI, "getTree").mockResolvedValue({ nodes: [] })
  vi.spyOn(sessionAPI, "getSummary").mockImplementation(async () => {
    return { agents: ["root"], totals: { turns: ++turns } }
  })
  const chat = useChatStore("g1")
  chat.initForInstance = vi.fn() // don't open a real WS in the test
  chat.messagesByTab = { root: [] }
  const detail = useSessionDetailStore("g1")
  detail.live = true
  await detail.load("g1")

  const wrapper = mount(AgentInspectorTab, {
    props: { tab: { target: "g1" } },
    global: { stubs: { SessionViewerPage: true, InspectorHeader: true } },
  })
  await flushPromises()
  const says = async () => {
    chat.messagesByTab.root.push({ id: `m${chat.messagesByTab.root.length}` })
    await nextTick()
  }
  return { wrapper, chat, detail, says, read: () => detail.summary.totals.turns }
}

describe("AgentInspectorTab — follows the session", () => {
  it("reads on while a team works without a pause, seldom enough, and once at the end", async () => {
    vi.useFakeTimers()
    const { wrapper, chat, says, read } = await mountInspector()
    chat.processingByTab = { root: true }
    // A message every half second leaves no quiet moment to wait for.
    for (let i = 0; i < 40; i++) {
      await says()
      await vi.advanceTimersByTimeAsync(500)
    }
    const during = read()
    expect(during).toBeGreaterThanOrEqual(5)
    expect(during).toBeLessThanOrEqual(11)
    chat.processingByTab = { root: false }
    await vi.advanceTimersByTimeAsync(20000)
    const after = read()
    expect(after).toBeGreaterThan(during)
    await vi.advanceTimersByTimeAsync(60000)
    expect(read()).toBe(after)
    wrapper.unmount()
  })

  it("reads again by itself after a reading that failed, and not once it is closed", async () => {
    vi.useFakeTimers()
    const { wrapper, chat, detail, says, read } = await mountInspector()
    const index = sessionAPI.getHistoryIndex
    index.mockRejectedValue(new Error("away"))
    await says()
    await vi.advanceTimersByTimeAsync(1500)
    expect(detail.behind).toBe(true)
    expect(read()).toBeGreaterThan(1)
    index.mockResolvedValue({ meta: { name: "back" }, targets: ["root", "ben"] })
    // Nobody works and nothing is said: nothing else than the failure asks for it.
    await vi.advanceTimersByTimeAsync(10000)
    expect(detail.behind).toBe(false)
    expect(detail.targets).toEqual(["root", "ben"])

    // It was stopped: what it had stays, and nothing tries to read more.
    index.mockRejectedValue({ response: { status: 404 } })
    await says()
    await vi.advanceTimersByTimeAsync(3000)
    const before = index.mock.calls.length
    await vi.advanceTimersByTimeAsync(60000)
    expect([detail.behind, detail.targets.length]).toEqual([false, 2])
    expect(index.mock.calls.length).toBe(before)

    // Closed while it reads and the team works on.
    let answer
    index.mockImplementation(() => new Promise((resolve) => (answer = resolve)))
    chat.processingByTab = { root: true }
    await vi.advanceTimersByTimeAsync(12000)
    const asked = index.mock.calls.length
    wrapper.unmount()
    answer({ meta: {}, targets: ["root"] })
    await vi.advanceTimersByTimeAsync(60000)
    expect(index.mock.calls.length).toBe(asked)
  })

  it("rests while nobody sees the page and catches up when it is seen again", async () => {
    vi.useFakeTimers()
    const { wrapper, says, read } = await mountInspector()
    const turn = (state) => {
      Object.defineProperty(document, "visibilityState", { configurable: true, get: () => state })
      document.dispatchEvent(new Event("visibilitychange"))
    }
    turn("hidden")
    await says()
    await vi.advanceTimersByTimeAsync(20000)
    expect(read()).toBe(1)
    turn("visible")
    await vi.advanceTimersByTimeAsync(2000)
    expect(read()).toBe(2)
    wrapper.unmount()
  })
})

describe("AgentInspectorTab — view owner", () => {
  it("makes its chat scope the owner of the views in the embedded viewer", async () => {
    const seen = []
    const Viewer = defineComponent({
      setup() {
        seen.push(injectViewOwner())
        return () => h("div")
      },
    })
    useInstancesStore().list = [{ id: "g1", session_id: "s1", creatures: [{ name: "writer" }] }]
    useChatStore("g1").initForInstance = vi.fn()
    const wrapper = mount(AgentInspectorTab, {
      props: { tab: { target: "g1" } },
      global: { stubs: { SessionViewerPage: Viewer, InspectorHeader: true } },
    })
    await flushPromises()
    expect(seen).toEqual(["g1"])
    wrapper.unmount()
  })
})
