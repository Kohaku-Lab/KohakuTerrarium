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
import ViewProposalBar from "@/features/chat/widgets/view/ViewProposalBar.vue"
import {
  CONFIRM_GRACE_MS,
  onViewWidgetAck,
  onViewWidgetClose,
  onViewWidgetOpen,
  resetViewController,
} from "@/features/chat/widgets/view/viewController"
import { findView, resetViews, viewsOwnedBy } from "@/features/chat/widgets/view/views"
import { useSessionDetailStore } from "@/state/sessions/saved/sessionDetail"
import { sessionAPI } from "@/platform/api/api"

class Socket {
  constructor(url) {
    this.url = url
  }
  close() {}
}

const VIEW = "session.trace:alice"
const wrappers = []
let seq = 0

function mountTrace(owner = "alice") {
  const provide = { "kt:scope": null }
  if (owner) provide["kt:view-owner"] = owner
  const wrapper = shallowMount(TraceTab, {
    global: {
      provide,
      stubs: { "el-drawer": { template: "<div><slot /></div>" }, ViewProposalBar: false },
    },
  })
  wrappers.push(wrapper)
  return wrapper
}

function chatStore(scope = "alice") {
  const sent = []
  return {
    $id: `chat:${scope}`,
    sent,
    ownsInput: (ids) => ids?.includes("c_mine"),
    submitWidgetMessage: (tab, eventId, name, data) => {
      sent.push({ eventId, name, data })
      return true
    },
  }
}

function propose(store, args = { value: true }, revision = findView(VIEW).revision()) {
  const widget = {
    id: `w_${++seq}`,
    renderer: "kt.view",
    spec: {
      op: "propose",
      inputs: ["c_mine"],
      view: VIEW,
      action: "set_errors_only",
      args,
      revision,
    },
  }
  onViewWidgetOpen({ widget, store, tab: "alice" })
  return widget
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

const accept = (widget) => onViewWidgetAck({ widget, status: "accepted", kind: "message" })

const bar = (wrapper) => wrapper.find('[data-test="view-proposal"]')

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

describe("TraceTab as an adjustable view", () => {
  it("registers only with an owner; without one the filter works as before", async () => {
    const plain = mountTrace(null)
    await flushPromises()
    expect(plain.findAll("[data-index]")).toHaveLength(2)
    expect(viewsOwnedBy("alice")).toEqual([])
    expect(bar(plain).exists()).toBe(false)
    await userSets(plain, { errorsOnly: true })
    await flushPromises()
    expect(filters(plain).errorsOnly).toBe(true)
    expect(plain.findAll("[data-index]")).toHaveLength(1)
    await userSets(plain, { errorsOnly: false })
    plain.unmount()

    const owned = mountTrace()
    await flushPromises()
    const view = findView(VIEW)
    expect(view).toMatchObject({
      kind: "session.trace",
      owner: "alice",
      title: "sessionViewer.tabs.trace",
    })
    expect(view.state()).toEqual({ errors_only: false, agent: "alice" })
    expect(view.target()).toBe("alice")
    expect(Object.keys(view.actions)).toEqual(["set_errors_only"])
    expect(view.actions.set_errors_only.args).toEqual({ value: "boolean" })
    owned.unmount()
    expect(findView(VIEW)).toBe(null)
  })

  it("moves the revision on every filter change and rebinding, never on an unchanged reload", async () => {
    const wrapper = mountTrace()
    await flushPromises()
    const view = findView(VIEW)
    let rev = view.revision()
    const detail = useSessionDetailStore()
    detail.requestReload()
    await flushPromises()
    detail.requestReload()
    await flushPromises()
    expect(view.revision()).toBe(rev)
    for (const change of [
      { errorsOnly: true },
      { typeChips: ["tool"] },
      { search: "x" },
      { live: true },
    ]) {
      await userSets(wrapper, change)
      expect(view.revision()).toBe(rev + 1)
      rev = view.revision()
    }
    await userSets(wrapper, {})
    expect(view.revision()).toBe(rev)
    await detail.load("session-b")
    await flushPromises()
    expect(view.revision()).toBeGreaterThan(rev)
  })

  it("draws a proposal bar; Apply changes the filter and replies applied with the bumped revision", async () => {
    const wrapper = mountTrace()
    await flushPromises()
    const store = chatStore()
    const before = findView(VIEW).revision()
    const widget = propose(store)
    await flushPromises()
    expect(bar(wrapper).exists()).toBe(true)
    expect(bar(wrapper).text()).toContain("sessionViewer.trace.filters.errorsOnly")
    expect(bar(wrapper).text()).toContain("viewProposal.off")
    expect(bar(wrapper).text()).toContain("viewProposal.on")
    expect(store.sent).toEqual([])
    expect(filters(wrapper).errorsOnly).toBe(false)

    await wrapper.get('[data-test="view-proposal-apply"]').trigger("click")
    expect(filters(wrapper).errorsOnly).toBe(true)
    expect(store.sent).toEqual([
      {
        eventId: widget.id,
        name: "result",
        data: {
          outcome: "applied",
          state: { errors_only: true, agent: "alice" },
          revision: before + 1,
        },
      },
    ])
    expect(findView(VIEW).revision()).toBe(before + 1)
    await flushPromises()
    expect(wrapper.findAll("[data-index]")).toHaveLength(1)
    expect(wrapper.find('[data-test="view-proposal-apply"]').exists()).toBe(false)
    expect(wrapper.find('[data-test="view-proposal-undo"]').exists()).toBe(false)
    accept(widget)
    await flushPromises()

    await wrapper.get('[data-test="view-proposal-undo"]').trigger("click")
    expect(filters(wrapper).errorsOnly).toBe(false)
    expect(store.sent).toHaveLength(1)
    await flushPromises()
    expect(bar(wrapper).exists()).toBe(false)
  })

  it("Cancel replies cancelled and leaves the filter alone", async () => {
    const wrapper = mountTrace()
    await flushPromises()
    const store = chatStore()
    propose(store)
    await flushPromises()
    await wrapper.get('[data-test="view-proposal-cancel"]').trigger("click")
    expect(store.sent.map((m) => m.data.outcome)).toEqual(["cancelled"])
    expect(filters(wrapper).errorsOnly).toBe(false)
    expect(bar(wrapper).exists()).toBe(false)
  })

  it("the user toggling any filter while pending answers stale and removes the bar", async () => {
    const wrapper = mountTrace()
    await flushPromises()
    const store = chatStore()
    propose(store)
    await flushPromises()
    await userSets(wrapper, { typeChips: ["tool"] })
    await flushPromises()
    expect(store.sent.map((m) => m.data)).toEqual([
      {
        outcome: "stale",
        state: { errors_only: false, agent: "alice" },
        revision: findView(VIEW).revision(),
      },
    ])
    expect(bar(wrapper).exists()).toBe(false)
  })

  it("an unchanged reload while pending keeps the proposal", async () => {
    const wrapper = mountTrace()
    await flushPromises()
    const store = chatStore()
    propose(store)
    useSessionDetailStore().requestReload()
    await flushPromises()
    expect(store.sent).toEqual([])
    expect(bar(wrapper).exists()).toBe(true)
  })

  it("unmounting while pending answers unavailable once", async () => {
    const wrapper = mountTrace()
    await flushPromises()
    const store = chatStore()
    propose(store)
    await flushPromises()
    wrapper.unmount()
    expect(store.sent.map((m) => m.data)).toEqual([{ outcome: "unavailable" }])
  })

  it("the widget closing removes the bar and sends nothing; the Undo goes on the next change", async () => {
    const wrapper = mountTrace()
    await flushPromises()
    const store = chatStore()
    const widget = propose(store)
    await flushPromises()
    onViewWidgetClose({ widget, store, tab: "alice" })
    await flushPromises()
    expect(bar(wrapper).exists()).toBe(false)
    expect(store.sent).toEqual([])

    accept(propose(store))
    await flushPromises()
    await wrapper.get('[data-test="view-proposal-apply"]').trigger("click")
    accept({ id: `w_${seq}` })
    await flushPromises()
    expect(wrapper.find('[data-test="view-proposal-undo"]').exists()).toBe(true)
    await userSets(wrapper, { search: "boom" })
    await flushPromises()
    expect(wrapper.find('[data-test="view-proposal-undo"]').exists()).toBe(false)

    const last = propose(store, { value: false })
    await flushPromises()
    await wrapper.get('[data-test="view-proposal-apply"]').trigger("click")
    accept(last)
    await flushPromises()
    await wrapper.get('[data-test="view-proposal-dismiss"]').trigger("click")
    expect(bar(wrapper).exists()).toBe(false)
    expect(filters(wrapper).errorsOnly).toBe(false)
  })

  it("a proposal for the value already shown is unchanged and draws nothing", async () => {
    const wrapper = mountTrace()
    await flushPromises()
    const store = chatStore()
    propose(store, { value: false })
    await flushPromises()
    expect(store.sent.map((m) => m.data.outcome)).toEqual(["unchanged"])
    expect(bar(wrapper).exists()).toBe(false)
    expect(ViewProposalBar).toBeTruthy()
  })
})

describe("TraceTab view: revisions, confirmation and the creature shown", () => {
  it("an Apply the server never accepts is undone, with one line saying so", async () => {
    const wrapper = mountTrace()
    await flushPromises()
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] })
    try {
      const store = chatStore()
      propose(store)
      await flushPromises()
      await wrapper.get('[data-test="view-proposal-apply"]').trigger("click")
      expect(filters(wrapper).errorsOnly).toBe(true)
      vi.advanceTimersByTime(CONFIRM_GRACE_MS)
      await flushPromises()
      expect(filters(wrapper).errorsOnly).toBe(false)
      expect(wrapper.find('[data-test="view-proposal-notice"]').text()).toContain(
        "viewProposal.rolledBack",
      )
      expect(wrapper.find('[data-test="view-proposal-undo"]').exists()).toBe(false)
      await wrapper.get('[data-test="view-proposal-notice-dismiss"]').trigger("click")
      expect(bar(wrapper).exists()).toBe(false)
    } finally {
      vi.useRealTimers()
    }
  })

  it("a remount never repeats a revision, so an old proposal is stale", async () => {
    const first = mountTrace()
    await flushPromises()
    const listed = findView(VIEW).revision()
    first.unmount()
    const second = mountTrace()
    await flushPromises()
    let changes = 0
    while (findView(VIEW).revision() < listed && changes < 50) {
      await userSets(second, { search: `s${changes++}` })
    }
    const store = chatStore()
    propose(store, { value: true }, listed)
    await flushPromises()
    expect(store.sent.map((m) => m.data.outcome)).toEqual(["stale"])
    expect(bar(second).exists()).toBe(false)
  })

  it("is offered only to the chat tab of the agent it shows, and says which agent that is", async () => {
    sessionAPI.getSummary.mockResolvedValue({ agents: ["alice", "bob"] })
    await useSessionDetailStore().load("session-b")
    const wrapper = mountTrace()
    await flushPromises()
    const store = chatStore()
    const list = (tab) => {
      const widget = {
        id: `w_${++seq}`,
        renderer: "kt.view",
        spec: { op: "list", inputs: ["c_mine"] },
      }
      onViewWidgetOpen({ widget, store, tab })
      return store.sent.find((m) => m.eventId === widget.id).data.views
    }
    expect(list("bob")).toEqual([])
    expect(list("alice").map((v) => v.state)).toEqual([{ errors_only: false, agent: "alice" }])
    await userSets(wrapper, { agent: "bob" })
    await flushPromises()
    expect(list("alice")).toEqual([])
    expect(list("bob").map((v) => v.state)).toEqual([{ errors_only: false, agent: "bob" }])
  })
})
