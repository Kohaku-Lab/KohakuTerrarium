import { flushPromises, shallowMount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { nextTick, reactive } from "vue"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

const state = vi.hoisted(() => ({ route: null, router: { replace: vi.fn() } }))

vi.mock("@tanstack/vue-virtual", async () => {
  const { ref } = await import("vue")
  return {
    useVirtualizer: (options) =>
      ref({
        getVirtualItems: () =>
          Array.from({ length: options.value.count }, (_, index) => ({
            index,
            key: options.value.getItemKey(index),
            start: index * 46,
          })),
        getTotalSize: () => 0,
        measureElement: vi.fn(),
        measure: vi.fn(),
        scrollToIndex: vi.fn(),
      }),
  }
})
vi.mock("vue-router", () => ({
  useRoute: () => state.route,
  useRouter: () => state.router,
}))
vi.mock("@/platform/api/api", () => ({
  sessionAPI: {
    getHistoryIndex: vi.fn(),
    getTree: vi.fn(),
    getSummary: vi.fn(),
    getTurns: vi.fn(),
    getTimeline: vi.fn(),
  },
}))
vi.mock("@/platform/ws/wsUrl", () => ({
  openSocket: (path) => new WebSocket(`ws://localhost${path}`),
}))
vi.mock("@/platform/i18n/i18n", () => ({
  useI18n: () => ({ t: (key) => key }),
}))

import TraceTab from "./TraceTab.vue"
import TraceFilters from "@/features/history/viewer/trace/TraceFilters.vue"
import { onViewWidgetOpen, resetViewController } from "@/features/chat/widgets/view/viewController"
import { resetViews, settingsOf, windowSaid } from "@/features/chat/widgets/view/views"
import { useSessionDetailStore } from "@/state/sessions/saved/sessionDetail"
import { sessionAPI } from "@/platform/api/api"

class Socket {
  constructor(url) {
    this.url = url
  }
  close() {}
}

const wrappers = []
let seq = 0

function mountTrace(owner = "alice") {
  const provide = { "kt:scope": null }
  if (owner) provide["kt:view-owner"] = owner
  const wrapper = shallowMount(TraceTab, {
    global: {
      provide,
      stubs: { "el-drawer": { template: "<div><slot /></div>" }, ViewChangeLine: false },
    },
  })
  wrappers.push(wrapper)
  return wrapper
}

/** Let the creature set "Errors only" `to` for the message `said`; returns its answer. */
async function creatureSets(to, said) {
  const answers = []
  const store = {
    $id: "chat:alice",
    creatureForTab: (tab) => tab,
    submitWidgetMessage: (tab, id, name, data) => answers.push(data) > 0,
  }
  const spec = {
    page: said.page,
    message: said.message,
    op: "set",
    change: "trace_errors_only",
    to,
  }
  onViewWidgetOpen({ widget: { id: `w_${++seq}`, spec }, store, tab: "alice" })
  await vi.waitFor(() => expect(answers).toHaveLength(1))
  await flushPromises()
  return answers[0]
}

function filters(wrapper) {
  return wrapper.findComponent(TraceFilters).props("modelValue")
}

async function userSets(wrapper, changes) {
  wrapper
    .findComponent(TraceFilters)
    .vm.$emit("update:modelValue", { ...filters(wrapper), ...changes })
  await nextTick()
}

const line = (wrapper) => wrapper.find("[data-test=view-change]")

beforeEach(async () => {
  setActivePinia(createPinia())
  resetViews()
  resetViewController()
  state.route = reactive({ query: {} })
  vi.stubGlobal("WebSocket", Socket)
  sessionAPI.getHistoryIndex.mockReset().mockResolvedValue({ meta: {}, targets: ["alice"] })
  sessionAPI.getTree.mockReset().mockResolvedValue(null)
  sessionAPI.getSummary.mockReset().mockResolvedValue({ agents: ["alice"] })
  sessionAPI.getTurns.mockReset().mockImplementation(async (name, { agent, offset }) => ({
    agent,
    turns: [{ turn_index: 1 }, { turn_index: 2, has_error: true }],
    total: 2,
    offset,
  }))
  sessionAPI.getTimeline.mockReset().mockResolvedValue({ spans: [], truncated: false })
  await useSessionDetailStore().load("session-a")
})

afterEach(() => {
  wrappers.splice(0).forEach((w) => w.unmount())
  vi.unstubAllGlobals()
})

describe("Trace, changed by a creature", () => {
  it("shows only errors at once, and all turns again after Undo", async () => {
    const wrapper = mountTrace()
    await flushPromises()
    const said = windowSaid("alice")
    expect(said.can).toEqual({ trace_errors_only: ["on", "off"] })
    expect(wrapper.findAll("[data-index]")).toHaveLength(2)

    const answer = await creatureSets("on", said)
    expect(answer).toMatchObject({ outcome: "changed", shows: { trace_errors_only: "on" } })
    expect(wrapper.findAll("[data-index]")).toHaveLength(1)
    expect(line(wrapper).text()).toContain("viewChange.errorsOn")

    await wrapper.get("[data-test=view-change-undo]").trigger("click")
    await flushPromises()
    expect(wrapper.findAll("[data-index]")).toHaveLength(2)
    expect(line(wrapper).exists()).toBe(false)
  })

  it("leaves a filter alone that the person has changed since, and a reload is no change", async () => {
    const wrapper = mountTrace()
    await flushPromises()
    let said = windowSaid("alice")
    await userSets(wrapper, { typeChips: ["tool"] })
    expect((await creatureSets("on", said)).outcome).toBe("moved")
    expect(filters(wrapper)).toMatchObject({ errorsOnly: false, typeChips: ["tool"] })

    said = windowSaid("alice")
    useSessionDetailStore().requestReload()
    await flushPromises()
    expect((await creatureSets("on", said)).outcome).toBe("changed")
    // The line belongs to what the creature showed; the person's next filter ends it.
    await userSets(wrapper, { search: "boom" })
    expect(line(wrapper).exists()).toBe(false)
  })

  it("is there only in a record beside a chat, and only while it is shown", async () => {
    const saved = mountTrace(null)
    await flushPromises()
    expect(settingsOf("alice")).toEqual({})
    await userSets(saved, { errorsOnly: true })
    await flushPromises()
    expect(saved.findAll("[data-index]")).toHaveLength(1)
    const live = mountTrace()
    await flushPromises()
    expect(Object.keys(settingsOf("alice"))).toEqual(["trace_errors_only"])
    live.unmount()
    expect(settingsOf("alice")).toEqual({})
  })
})
