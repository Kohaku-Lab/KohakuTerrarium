import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

const INSTANCE = { id: "sid", graph_id: "sid", creatures: [{ name: "alice" }] }
const pending = vi.hoisted(() => ({
  load: undefined,
  init: vi.fn(),
  start: vi.fn(),
  review: vi.fn(),
  away: "",
}))

vi.mock("@/stores/instances", () => ({
  useInstancesStore: () => ({
    current: null,
    list: [],
    fetchOne: vi.fn(async () => (pending.load === undefined ? INSTANCE : pending.load)),
  }),
}))
vi.mock("@/stores/chat", () => ({
  useChatStore: () => ({
    _instanceId: null,
    activeTab: null,
    attentionByTab: {},
    awayMachine: pending.away,
    _reviewWaiting: pending.review,
    initForInstance: pending.init,
    resetForRouteSwitch: vi.fn(),
    markAttentionRead: vi.fn(),
  }),
}))
vi.mock("@/stores/editor", () => ({ useEditorStore: () => ({ openFile: vi.fn() }) }))
vi.mock("@/stores/layout", () => ({
  useLayoutStore: () => ({
    allPresets: {},
    activePresetId: null,
    loadInstanceOverrides: vi.fn(),
    getInstancePresetId: () => null,
    switchPreset: vi.fn(),
    rememberInstancePreset: vi.fn(),
  }),
}))
vi.mock("@/stores/tabs", () => ({
  useTabsStore: () => ({ tabGroups: {}, focusedGroup: null, detach: vi.fn() }),
}))
vi.mock("@/components/cluster/away/MachineNotice.vue", () => ({
  __esModule: true,
  default: { props: ["machine"], template: "<div data-test='notice'>{{ machine.nodeId }}</div>" },
}))
vi.mock("@/composables/useArtifactDetector", () => ({ useArtifactDetector: vi.fn() }))
vi.mock("@/composables/useVisibilityInterval", () => ({
  createVisibilityInterval: () => ({ start: pending.start, stop: vi.fn() }),
}))
vi.mock("@/components/session-v2/SessionShellV2.vue", () => ({
  __esModule: true,
  default: {
    props: ["machine", "refresh"],
    template: "<div data-test='shell-v2' :data-machine='machine?.nodeId' @click='refresh' />",
  },
}))
vi.mock("@/components/session-v2/touch/TouchSession.vue", () => ({
  __esModule: true,
  default: { template: "<div />" },
}))
vi.mock("@/components/shell/CompactWorkspaceShell.vue", () => ({
  __esModule: true,
  default: { template: "<div data-test='shell-phone' />" },
}))
vi.mock("@/components/layout/WorkspaceShell.vue", () => ({
  __esModule: true,
  default: { template: "<div data-test='shell-v1' />" },
}))

vi.mock("@/components/setup/lessons/SetupBar.vue", () => ({
  __esModule: true,
  default: { props: ["kind"], template: "<div data-test='setup-bar'>{{ kind }}</div>" },
}))

import AttachTab from "./AttachTab.vue"
import { follow, followedReturns } from "@/components/setup/state"
import { _resetUiVersionForTests, useUiVersion } from "@/components/session-v2/model/useUiVersion"
import { _resetDensityForTests, useDensity } from "@/composables/useDensity"
import { useClusterStore } from "@/stores/cluster"
import { useConversationsStore } from "@/stores/conversations"
import { useI18n } from "@/utils/i18n"

const t = (key) => useI18n().t(key)

async function shellShown() {
  const w = mount(AttachTab, { props: { tab: { id: "attach:sid", target: "sid" } } })
  await flushPromises()
  await vi.dynamicImportSettled()
  await flushPromises()
  const shown = ["shell-phone", "shell-v2", "shell-v1"].filter((t) =>
    w.find(`[data-test='${t}']`).exists(),
  )
  w.unmount()
  return shown
}

beforeEach(() => {
  setActivePinia(createPinia())
  pending.load = undefined
  pending.away = ""
  pending.review.mockClear()
  pending.init.mockClear()
  pending.start.mockClear()
  _resetUiVersionForTests()
  _resetDensityForTests()
})

afterEach(() => {
  useDensity().setOverride("auto")
})

describe("AttachTab shell choice", () => {
  it("does not reattach or start polling after unmount during the initial fetch", async () => {
    let resolve
    pending.load = new Promise((done) => {
      resolve = done
    })
    const w = mount(AttachTab, { props: { tab: { id: "attach:sid", target: "sid" } } })
    w.unmount()
    resolve(INSTANCE)
    await flushPromises()
    expect(pending.init).not.toHaveBeenCalled()
    expect(pending.start).not.toHaveBeenCalled()
  })

  it("puts the bar of the guide over the session it follows, and over no other", async () => {
    const bar = async () => {
      const w = mount(AttachTab, { props: { tab: { id: "attach:sid", target: "sid" } } })
      await flushPromises()
      await vi.dynamicImportSettled()
      await flushPromises()
      const found = w.find("[data-test='setup-bar']")
      const kind = found.exists() ? found.text() : ""
      w.unmount()
      return kind
    }
    expect(await bar()).toBe("")
    follow("other")
    expect(await bar()).toBe("")
    follow("sid", "first")
    expect(await bar()).toBe("first")
    follow(null)
    pending.load = { ...INSTANCE, llm_name: "demo/demo-en" }
    expect(await bar()).toBe("demo")
  })

  it("waits for the session the tutorial brings back, and says when one is gone", async () => {
    pending.load = null
    follow("sid")
    const w = mount(AttachTab, { props: { tab: { id: "attach:sid", target: "sid" } } })
    followedReturns(true)
    await flushPromises()
    expect(w.text()).toBe(t("touch.session.loading"))
    followedReturns(false)
    await flushPromises()
    expect(w.text()).toContain(t("touch.session.gone"))
    follow(null)
    w.unmount()
  })

  it("on a phone shows v2 (with its own phone layout), or the classic phone shell under v1", async () => {
    useDensity().setOverride("compact")
    useUiVersion().setUiVersion("v2")
    expect(await shellShown()).toEqual(["shell-v2"])
    useUiVersion().setUiVersion("v1")
    expect(await shellShown()).toEqual(["shell-phone"])
  })

  it("follows the desktop shell setting above phone width", async () => {
    useDensity().setOverride("regular")
    useUiVersion().setUiVersion("v2")
    expect(await shellShown()).toEqual(["shell-v2"])
    useUiVersion().setUiVersion("v1")
    expect(await shellShown()).toEqual(["shell-v1"])
  })
})

describe("AttachTab while the session's machine is away", () => {
  const AWAY = [{ nodeId: "desk", since: 1, sessions: ["sid"] }]
  let cluster

  beforeEach(() => {
    cluster = useClusterStore()
    cluster.mode = "lab-host"
    cluster.connected = ["lab-pc"]
    vi.spyOn(cluster, "refreshAway").mockResolvedValue()
    useDensity().setOverride("regular")
    useUiVersion().setUiVersion("v2")
  })

  async function open() {
    const w = mount(AttachTab, { props: { tab: { id: "attach:sid", target: "sid" } } })
    await flushPromises()
    await vi.dynamicImportSettled()
    await flushPromises()
    return w
  }

  it("names the machine instead of saying the session is gone, and shows the session once it runs", async () => {
    pending.load = null
    cluster.away = AWAY
    const w = await open()
    expect(w.find("[data-test='notice']").text()).toBe("desk")
    expect(w.find("[data-test='shell-v2']").exists()).toBe(false)

    pending.load = INSTANCE
    cluster.away = []
    await flushPromises()
    await vi.dynamicImportSettled()
    await flushPromises()
    expect(w.find("[data-test='notice']").exists()).toBe(false)
    expect(w.find("[data-test='shell-v2']").attributes("data-machine")).toBeUndefined()
    w.unmount()
  })

  it("keeps an open session readable, and lets go of it when the machine is back without it", async () => {
    const w = await open()
    pending.load = null
    cluster.away = AWAY
    await w.find("[data-test='shell-v2']").trigger("click")
    await flushPromises()
    expect(w.find("[data-test='shell-v2']").attributes("data-machine")).toBe("desk")

    cluster.connected = ["lab-pc", "desk"]
    cluster.away = []
    await flushPromises()
    expect(w.find("[data-test='shell-v2']").exists()).toBe(false)
    w.unmount()
  })

  it("asks again what waits when the page is seen again, only while the machine is away", async () => {
    const seen = () => document.dispatchEvent(new Event("visibilitychange"))
    const running = await open()
    seen()
    expect(pending.review).not.toHaveBeenCalled()
    running.unmount()

    pending.away = "desk"
    const w = await open()
    seen()
    expect(pending.review).toHaveBeenCalledTimes(1)
    w.unmount()
    seen()
    expect(pending.review).toHaveBeenCalledTimes(1)
  })

  it("offers to start a stopped session again", async () => {
    pending.load = null
    const conversations = useConversationsStore()
    conversations.rows = [{ id: "c", saved_name: "sid", node_id: "lab-pc", is_live: false }]
    const resume = vi.spyOn(conversations, "resume").mockResolvedValue("sid")
    const w = await open()
    pending.load = INSTANCE
    await w.find("[data-test='attach-resume']").trigger("click")
    await flushPromises()
    expect(resume.mock.calls[0][0].saved_name).toBe("sid")
    expect(w.find("[data-test='shell-v2']").exists()).toBe(true)
    w.unmount()
  })

  it("tells the shell that the machine is silent while the session is still listed", async () => {
    pending.load = { ...INSTANCE, home_node: "lab-pc" }
    const w = await open()
    expect(w.find("[data-test='shell-v2']").attributes("data-machine")).toBeUndefined()
    cluster.setSilent(["lab-pc"])
    await flushPromises()
    expect(w.find("[data-test='shell-v2']").attributes("data-machine")).toBe("lab-pc")
    w.unmount()
  })
})
