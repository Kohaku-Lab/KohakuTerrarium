import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/utils/api", () => ({ projectsAPI: {}, sessionAPI: {}, attachAPI: {} }))
vi.mock("@/utils/i18n", () => ({
  useI18n: () => ({ t: (key) => key }),
  translate: (_l, key) => key,
}))
vi.mock("@/utils/nativeMenu", () => ({
  nativeMenuSupported: vi.fn(() => false),
  showNativeMenu: vi.fn(),
}))
vi.mock("element-plus", () => ({
  ElMessage: { error: vi.fn(), success: vi.fn() },
  ElMessageBox: { confirm: vi.fn(), prompt: vi.fn() },
}))

import RailRunning from "./RailRunning.vue"
import { useConversationsStore } from "@/stores/conversations"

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
    expect(wrapper.find('[data-test="lab.rail.runningEmpty"]').exists()).toBe(false)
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
})
