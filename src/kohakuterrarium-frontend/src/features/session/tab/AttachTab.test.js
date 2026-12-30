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
  known: null,
}))

vi.mock("@/state/sessions/instances", () => ({
  useInstancesStore: () => ({
    current: null,
    list: [],
    fetchOne: vi.fn(async () => (pending.load === undefined ? INSTANCE : pending.load)),
    peekAway: vi.fn(async () => pending.known),
  }),
}))
vi.mock("@/features/chat/store/chat", () => ({
  useChatStore: () => ({
    _instanceId: null,
    activeTab: null,
    attentionByTab: {},
    awayMachine: pending.away,
    awayByTab: {},
    _reviewWaiting: pending.review,
    initForInstance: pending.init,
    resetForRouteSwitch: vi.fn(),
    markAttentionRead: vi.fn(),
  }),
}))
vi.mock("@/state/tabs/tabs", () => ({
  useTabsStore: () => ({
    tabGroups: {},
    focusedGroup: null,
    detach: vi.fn(),
    closeDeleted: () => true,
    updateSurfaceMeta: vi.fn(),
  }),
}))
vi.mock("@/features/cluster/away/MachineNotice.vue", () => ({
  __esModule: true,
  default: { props: ["machine"], template: "<div data-test='notice'>{{ machine.nodeId }}</div>" },
}))
vi.mock("@/platform/api/api", async (original) => {
  const real = await original()
  return { ...real, sessionAPI: { ...real.sessionAPI, describeDeletion: vi.fn() } }
})
vi.mock("@/features/session/model/canvas/useArtifactDetector", () => ({
  useArtifactDetector: vi.fn(),
}))
vi.mock("@/platform/time/useVisibilityInterval", () => ({
  createVisibilityInterval: () => ({ start: pending.start, stop: vi.fn() }),
}))
vi.mock("@/features/session/SessionShellV2.vue", () => ({
  __esModule: true,
  default: {
    props: ["machine", "refresh"],
    template: "<div data-test='shell-v2' :data-machine='machine?.nodeId' @click='refresh' />",
  },
}))
vi.mock("@/features/session/touch/TouchSession.vue", () => ({
  __esModule: true,
  default: { template: "<div />" },
}))

vi.mock("@/features/setup/lessons/SetupBar.vue", () => ({
  __esModule: true,
  default: { props: ["kind"], template: "<div data-test='setup-bar'>{{ kind }}</div>" },
}))

vi.mock(
  "@/platform/ws/serverChanges/feed",
  () => import("@/platform/ws/serverChanges/testing/news"),
)

import { tellChanged } from "@/platform/ws/serverChanges/testing/news"
import AttachTab from "./AttachTab.vue"
import { follow, followedReturns } from "@/state/setup/state"
import { _resetDensityForTests, useDensity } from "@/platform/device/useDensity"
import { useClusterStore } from "@/state/machines/cluster"
import { useConversationsStore } from "@/state/sessions/conversations"
import { sessionAPI } from "@/platform/api/api"
import { draftKeyFor } from "@/features/chat/composer/drafts"
import { useAuthStore } from "@/platform/hosts/auth"
import { stubServers } from "@/platform/hosts/testing/fakeServers"
import { useI18n } from "@/platform/i18n/i18n"

const t = (key) => useI18n().t(key)

beforeEach(() => {
  setActivePinia(createPinia())
  stubServers({ "": {} })
  pending.load = undefined
  pending.away = ""
  pending.known = null
  pending.review.mockClear()
  sessionAPI.describeDeletion.mockReset()
  pending.init.mockClear()
  pending.start.mockClear()
  _resetDensityForTests()
})

afterEach(() => {
  vi.unstubAllGlobals()
  useDensity().setOverride("auto")
})

describe("AttachTab", () => {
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

  it("says that a session was deleted, also when that happens later, and offers no way to it", async () => {
    pending.load = null
    const conversations = useConversationsStore()
    conversations.rows = [{ id: "c", saved_name: "sid", is_live: false }]
    sessionAPI.describeDeletion.mockResolvedValue({ files: 0 })
    const w = mount(AttachTab, { props: { tab: { id: "attach:sid", target: "sid" } } })
    await flushPromises()
    expect(w.find("[data-test='attach-resume']").exists()).toBe(true)

    // The server that cannot be asked says nothing about it.
    sessionAPI.describeDeletion.mockRejectedValueOnce(new Error("offline"))
    conversations.rows = []
    await flushPromises()
    expect(w.text()).toContain(t("touch.session.gone"))
    const gone = Object.assign(new Error("404"), { response: { status: 404 } })
    sessionAPI.describeDeletion.mockRejectedValue(gone)
    await w.get("[data-test='attach-retry']").trigger("click")
    await flushPromises()
    expect(w.text()).toBe(t("touch.session.unsaved"))
    expect(w.find("button").exists()).toBe(false)
    w.unmount()
  })
})

it("says so when another window deletes the stopped session it shows", async () => {
  pending.load = null
  useConversationsStore().rows = [{ id: "c", saved_name: "sid", is_live: false }]
  sessionAPI.describeDeletion.mockResolvedValue({ files: 0 })
  const w = mount(AttachTab, { props: { tab: { id: "attach:sid", target: "sid" } } })
  await flushPromises()
  sessionAPI.describeDeletion.mockRejectedValue({ response: { status: 404 } })
  tellChanged("saved_sessions")
  await flushPromises()
  expect(w.text()).toBe(t("touch.session.unsaved"))
  w.unmount()
})

it.each([
  ["a list read before the tab came tells its name", true, ["file"], "attach-resume"],
  ["no list has told its name", false, [], "attach-retry"],
])(
  "a session stopped elsewhere is not taken for a deleted one: %s",
  async (_, isListed, asked, offers) => {
    const conversations = useConversationsStore()
    const row = { id: "c", saved_name: "file", runtime_id: "sid", is_live: true }
    if (isListed) conversations.rows = [row]
    const draft = draftKeyFor("sid", "alice")
    localStorage.setItem(draft, "half a thought")
    sessionAPI.describeDeletion.mockImplementation(async (name) => {
      if (name !== "file") throw { response: { status: 404 } }
      return { files: 1 }
    })
    const w = mount(AttachTab, { props: { tab: { id: "attach:sid", target: "sid" } } })
    await flushPromises()
    await vi.dynamicImportSettled()
    await flushPromises()

    pending.load = null
    if (isListed) conversations.rows = [{ ...row, runtime_id: null, is_live: false }]
    await w.get("[data-test='shell-v2']").trigger("click")
    await flushPromises()
    expect(w.find(`[data-test='${offers}']`).exists()).toBe(true)
    expect(sessionAPI.describeDeletion.mock.calls.flat()).toEqual(asked)
    expect(localStorage.getItem(draft)).toBe("half a thought")
    localStorage.removeItem(draft)
    w.unmount()
  },
)

it("keeps a session that only the login of before knows, when accounts are turned off", async () => {
  const servers = { "": { accounts: "required", users: { cookie: { id: 2, username: "ben" } } } }
  stubServers(servers)
  await useAuthStore().check()
  const w = mount(AttachTab, { props: { tab: { id: "attach:sid", target: "sid" } } })
  await flushPromises()
  await vi.dynamicImportSettled()
  await flushPromises()
  servers[""] = {}
  pending.load = null
  sessionAPI.describeDeletion.mockRejectedValue({ response: { status: 404 } })
  await useAuthStore().check()
  await w.get("[data-test='shell-v2']").trigger("click")
  await flushPromises()
  expect(w.find("[data-test='attach-retry']").exists()).toBe(true)
  w.unmount()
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

  it("shows a session opened meanwhile as the server knew it last", async () => {
    pending.load = null
    pending.known = INSTANCE
    cluster.away = AWAY
    const w = await open()
    expect(w.find("[data-test='shell-v2']").attributes("data-machine")).toBe("desk")
    expect(pending.init).toHaveBeenCalledWith(INSTANCE, { initialTab: null })
    w.unmount()
  })

  it("shows it again when the server says only later that its machine left", async () => {
    const w = await open()
    pending.load = null
    pending.known = INSTANCE
    await w.find("[data-test='shell-v2']").trigger("click")
    await flushPromises()
    expect(w.find("[data-test='shell-v2']").exists()).toBe(false)

    cluster.away = AWAY
    await flushPromises()
    expect(w.find("[data-test='shell-v2']").attributes("data-machine")).toBe("desk")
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

  it("says that the creatures were removed, not that their machine is away", async () => {
    const w = await open()
    pending.load = null
    cluster.away = [{ nodeId: "desk", since: 1, sessions: [], removed: ["sid"] }]
    await w.find("[data-test='shell-v2']").trigger("click")
    await flushPromises()
    expect(w.find("[data-test='notice']").exists()).toBe(false)
    expect(w.find("[data-test='shell-v2']").exists()).toBe(false)
    expect(w.text()).toContain(t("machine.removed"))
    w.unmount()
  })

  it("asks again what waits when another device answered, only while the machine is away", async () => {
    const running = await open()
    tellChanged("held")
    expect(pending.review).not.toHaveBeenCalled()
    running.unmount()

    pending.away = "desk"
    const w = await open()
    tellChanged("held")
    expect(pending.review).toHaveBeenCalledTimes(1)
    w.unmount()
    tellChanged("held")
    expect(pending.review).toHaveBeenCalledTimes(1)
  })

  it("offers to start a stopped session again", async () => {
    pending.load = null
    const conversations = useConversationsStore()
    conversations.rows = [{ id: "c", saved_name: "kept", node_id: "lab-pc", is_live: false }]
    const resume = vi.spyOn(conversations, "resume").mockResolvedValue("sid")
    const tab = { id: "attach:sid", target: "sid", saved_name: "kept" }
    const w = mount(AttachTab, { props: { tab } })
    await flushPromises()
    pending.load = INSTANCE
    await w.find("[data-test='attach-resume']").trigger("click")
    await flushPromises()
    expect(resume.mock.calls[0][0].saved_name).toBe("kept")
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

describe("somebody who had chosen the earlier session view", () => {
  it("gets the session view, and the layouts they saved stay stored", async () => {
    const saved = {
      "kt-session-shell": "v1",
      "kt.presets.user": '{"mine":{"id":"mine"}}',
      "kt.layout.activePreset": "mine",
      "kt.attach.sid.preset": "mine",
    }
    for (const [key, value] of Object.entries(saved)) localStorage.setItem(key, value)
    const w = mount(AttachTab, { props: { tab: { id: "attach:sid", target: "sid" } } })
    await flushPromises()
    await vi.dynamicImportSettled()
    await flushPromises()
    expect(w.find("[data-test='shell-v2']").exists()).toBe(true)
    w.unmount()
    for (const [key, value] of Object.entries(saved)) {
      expect(localStorage.getItem(key)).toBe(value)
      localStorage.removeItem(key)
    }
  })
})
