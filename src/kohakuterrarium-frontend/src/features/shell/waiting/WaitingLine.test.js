/** Who waits for the user, as the desktop's rail, session rows and Lab tiles show it. */

import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

vi.mock("@/platform/api/api", () => ({
  projectsAPI: {},
  sessionAPI: { listOpen: vi.fn(async () => []) },
  attachAPI: {},
}))
vi.mock("element-plus", () => ({ ElMessage: { error: vi.fn() }, ElMessageBox: {} }))

import LabSessionTile from "@/features/lab/desktop/LabSessionTile.vue"
import RailItem from "@/features/shell/rail/RailItem.vue"
import RailProjectRow from "@/features/shell/rail/RailProjectRow.vue"
import { _resetWaitingForTests, useWaiting } from "@/features/shell/waiting/useWaiting"
import { clearAttentionRegistry } from "@/features/attention/store/attention"
import { useChatStore } from "@/features/chat/store/chat"
import { useConversationsStore } from "@/features/shell/store/conversations"
import { useProjectsStore } from "@/features/shell/store/projects"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"

const row = (id, extra = {}) => ({
  id,
  runtime_id: id,
  is_live: true,
  status: "running",
  config_name: "Nightly",
  project: { id: "p" },
  // Another creature works, so the fold of all turns says "running".
  turn: { state: "running", started_at: "2026-12-23T00:00:00Z", now: "2026-12-23T00:00:05Z" },
  waiting: [],
  asks: [],
  _receivedAt: 5,
  ...extra,
})
const WAITS = {
  waiting: ["coder", "tester"],
  asks: [
    { creature: "coder", id: "e", tool: "bash", subagent: "", text: "rm -rf build", count: 2 },
  ],
}

let wrapper
beforeEach(() => {
  setActivePinia(createPinia())
  clearAttentionRegistry()
  _resetWaitingForTests()
})
afterEach(() => {
  wrapper?.unmount()
  _resetWaitingForTests()
})

it("a session row names who waits and the tool instead of 'running', and opens that creature", async () => {
  const conversations = useConversationsStore()
  conversations.rows = [row("g1", WAITS), row("g2")]
  wrapper = mount(RailItem, { props: { instance: conversations.rows[0] } })
  const line = wrapper.get('[data-test="waiting-line"]')
  expect(line.text()).toBe("coder · bash: rm -rf build+2")
  expect(line.attributes("title")).toBe("coder · bash: rm -rf build\ntester waits for you")
  expect(wrapper.find('[data-test="rail-turn"]').exists()).toBe(false)

  await line.trigger("click")
  const tabs = useTabsStore()
  expect(tabs.activeId).toBe("attach:g1")
  expect(useWaiting().led.value).toBe("g1")
  const chat = useChatStore("g1")
  const openTab = vi.spyOn(chat, "openTab").mockImplementation(() => {})
  chat._rootSourceName = "lead"
  chat._instanceGraphId = "g1"
  await flushPromises()
  expect(openTab.mock.calls).toEqual([["coder"]])

  await wrapper.setProps({ label: "coder" })
  expect(line.text()).toBe("bash: rm -rf build+2")
  await wrapper.setProps({ instance: conversations.rows[1] })
  expect(wrapper.find('[data-test="waiting-line"]').exists()).toBe(false)
  expect(wrapper.get('[data-test="rail-turn"]').text()).toContain("Running")
})

it("a folded project says it for its sessions, an open one leaves it to their rows", async () => {
  const conversations = useConversationsStore()
  conversations.rows = [row("g1", WAITS), row("g3", { ...WAITS, project: { id: "other" } })]
  const projects = useProjectsStore()
  projects.expanded = []
  vi.spyOn(projects, "loadSessions").mockResolvedValue()
  const project = { id: "p", name: "limiter", path: "/p", session_count: 1, running_count: 1 }
  wrapper = mount(RailProjectRow, { props: { project }, global: { stubs: { teleport: true } } })
  expect(wrapper.findAll('[data-test="waiting-line"]').map((l) => l.text())).toEqual([
    "coder · bash: rm -rf build+2",
  ])
  wrapper.unmount()
  projects.expanded = ["p"]
  wrapper = mount(RailProjectRow, {
    props: { project },
    global: { stubs: { teleport: true, RailItem: true } },
  })
  expect(wrapper.find('[data-test="waiting-line"]').exists()).toBe(false)
})

it("a Lab tile says it in place of its summary, and only then", async () => {
  useConversationsStore().rows = [row("g1", WAITS)]
  const session = (id) => ({
    id,
    name: "n",
    status: "busy",
    size: 2,
    hosts: ["h"],
    counts: { busy: 1 },
  })
  const digest = { summary: "Builds the limiter" }
  wrapper = mount(LabSessionTile, { props: { session: session("g1"), digest, level: "brief" } })
  expect(wrapper.get('[data-test="waiting-line"]').text()).toContain("coder · bash")
  expect(wrapper.find('[data-test="lab-tile-text"]').exists()).toBe(false)
  await wrapper.get('[data-test="waiting-line"]').trigger("click")
  expect(wrapper.emitted("focus")).toBeUndefined()
  await wrapper.setProps({ session: session("g2") })
  expect(wrapper.get('[data-test="lab-tile-text"]').text()).toBe("Builds the limiter")
})
