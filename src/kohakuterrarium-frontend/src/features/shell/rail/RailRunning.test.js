import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/platform/api/api", () => ({ projectsAPI: {}, sessionAPI: {}, attachAPI: {} }))
vi.mock("@/platform/i18n/i18n", () => ({
  useI18n: () => ({ t: (key) => key, locale: { value: "en" } }),
  translate: (_l, key) => key,
}))
vi.mock("@/platform/desktop/nativeMenu", () => ({
  nativeMenuSupported: vi.fn(() => false),
  showNativeMenu: vi.fn(),
}))
vi.mock("element-plus", () => ({
  ElMessage: { error: vi.fn(), success: vi.fn() },
  ElMessageBox: { confirm: vi.fn(), prompt: vi.fn() },
}))

import RailRunning from "./RailRunning.vue"
import { useClusterStore } from "@/features/cluster/store/cluster"
import { useConversationsStore } from "@/features/shell/store/conversations"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"

const OPEN = (id, extra = {}) => ({
  id,
  runtime_id: `rt-${id}`,
  is_live: true,
  config_name: `Config ${id}`,
  type: "creature",
  status: "running",
  last_active: "2026-12-11T00:00:00",
  ...extra,
})

const mountList = () => mount(RailRunning, { global: { stubs: { teleport: true } } })

beforeEach(() => {
  setActivePinia(createPinia())
  vi.clearAllMocks()
})
afterEach(() => vi.restoreAllMocks())

describe("RailRunning", () => {
  it("flattens every live row, not grouped by project", () => {
    const conversations = useConversationsStore()
    conversations.rows = [
      OPEN("one", { project: { id: "alpha" } }),
      OPEN("two", { project: { id: "beta" }, saved_name: "named-two" }),
      { id: "gone", runtime_id: null, is_live: false, config_name: "Ended" },
    ]
    const wrapper = mountList()
    const items = wrapper.findAll('[data-test="project-session-running"]')
    expect(items).toHaveLength(2)
    expect(wrapper.text()).toContain("Config one")
    expect(wrapper.text()).toContain("Config two")
    expect(wrapper.text()).not.toContain("Ended")
    expect(wrapper.text()).not.toContain("lab.rail.runningEmpty")
    wrapper.unmount()
  })

  it("leaves the session of a Gem to the Gem's own row, but not one the Gem started", () => {
    useConversationsStore().rows = [
      OPEN("home", { kept_by: { kind: "gem", id: "ruby" } }),
      OPEN("work", { kept_by: null }),
    ]
    const wrapper = mountList()
    expect(wrapper.findAll('[data-test="project-session-running"]')).toHaveLength(1)
    expect(wrapper.text()).toContain("Config work")
    wrapper.unmount()
  })

  it("shows the header count and the empty hint when nothing is live", () => {
    const conversations = useConversationsStore()
    conversations.rows = [{ id: "gone", is_live: false, config_name: "Ended" }]
    const wrapper = mountList()
    expect(wrapper.text()).toContain("lab.rail.running")
    expect(wrapper.text()).toContain("lab.rail.runningEmpty")
    expect(wrapper.text()).not.toContain("Ended")
    expect(wrapper.findAll('[data-test="project-session-running"]')).toHaveLength(0)
    wrapper.unmount()
  })

  it("keeps a session whose machine is away in its place, and a click opens its tab", async () => {
    const cluster = useClusterStore()
    cluster.mode = "lab-host"
    cluster.away = [{ nodeId: "desk", since: 1, sessions: ["s-two"] }]
    useConversationsStore().rows = [
      OPEN("one"),
      OPEN("two", { saved_name: "s-two", runtime_id: null, is_live: false }),
      OPEN("three"),
      OPEN("four", { saved_name: "s-four", runtime_id: null, is_live: false }),
    ]
    const wrapper = mountList()
    const names = wrapper.text().match(/Config (one|two|three|four)/g)
    expect(names).toEqual(["Config one", "Config two", "Config three"])
    expect(wrapper.findAll('[data-test="rail-away"]')).toHaveLength(1)
    await wrapper.find('[data-test="rail-away"]').trigger("click")
    expect(useTabsStore().activeTab).toMatchObject({ kind: "attach", target: "s-two" })
    wrapper.unmount()
  })

  it("keeps one of a machine that was not back since the server started, not one that ended", () => {
    const cluster = useClusterStore()
    cluster.mode = "lab-host"
    cluster.connected = []
    const stopped = { runtime_id: null, is_live: false, node_id: "desk" }
    useConversationsStore().rows = [
      OPEN("one", { ...stopped, saved_name: "s-one", stop_reason: "away" }),
      OPEN("two", { ...stopped, saved_name: "s-two", stop_reason: "coming" }),
      OPEN("three", { ...stopped, saved_name: "s-three", stop_reason: "" }),
    ]
    const wrapper = mountList()
    expect(wrapper.text().match(/Config (one|two|three)/g)).toEqual(["Config one", "Config two"])
    expect(wrapper.findAll('[data-test="rail-away"]')).toHaveLength(2)
    wrapper.unmount()
  })
})
