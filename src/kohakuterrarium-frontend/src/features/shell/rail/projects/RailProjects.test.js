import { flushPromises, mount } from "@vue/test-utils"
import "@/design/dialog/elementQuestions"
import { useProjectsStore } from "@/state/sessions/projects/projects"
import { useSessionDeleteStore } from "@/state/sessions/saved/sessionDelete"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest"

const api = vi.hoisted(() => ({
  projects: {
    list: vi.fn(),
    add: vi.fn(),
    update: vi.fn(),
    forget: vi.fn(),
    getSessionOrder: vi.fn(),
  },
  sessions: {
    list: vi.fn(),
    listOpen: vi.fn(),
    endConversation: vi.fn(),
    setTitle: vi.fn(),
    setMarks: vi.fn(),
    delete: vi.fn(),
  },
}))
const messages = vi.hoisted(() => ({
  error: vi.fn(),
  success: vi.fn(),
  prompt: vi.fn(),
  confirm: vi.fn(),
}))

vi.mock("@/platform/api/api", () => ({
  projectsAPI: api.projects,
  sessionAPI: api.sessions,
  attachAPI: {},
}))
vi.mock("@/platform/i18n/i18n", () => ({
  useI18n: () => ({ t: (key) => key }),
  translate: (_l, key) => key,
}))
vi.mock("@/platform/desktop/nativeMenu", () => ({
  nativeMenuSupported: vi.fn(() => false),
  showNativeMenu: vi.fn(),
}))
vi.mock("element-plus", () => ({
  ElMessage: { error: messages.error, success: messages.success },
  ElMessageBox: { prompt: messages.prompt, confirm: messages.confirm },
}))
vi.mock("@/features/newSession/NewSessionDialog.vue", () => ({
  default: {
    name: "NewSessionDialog",
    props: ["initialPwd", "initialNode"],
    emits: ["close"],
    template:
      "<div data-test='new-dialog' :data-pwd='initialPwd' :data-node='initialNode' @click=\"$emit('close')\" />",
  },
}))
vi.mock("@/design/dialog/DirectoryPickerDialog.vue", () => ({
  default: {
    name: "DirectoryPickerDialog",
    props: ["modelValue"],
    emits: ["update:modelValue", "pick"],
    template:
      "<div v-if='modelValue' data-test='picker'><button data-test='picker-pick' @click=\"$emit('pick', '/work/new'); $emit('update:modelValue', false)\" /></div>",
  },
}))

import RailProjects from "./RailProjects.vue"
import { DirectoryPicker } from "@/design/dialog/laterDialogs"
import { loadView } from "@/platform/pageVersion/lazyView"
import { nativeMenuSupported, showNativeMenu } from "@/platform/desktop/nativeMenu"
import { useClusterStore } from "@/state/machines/cluster"
import { useConversationsStore } from "@/state/sessions/conversations"
import { useTabsStore } from "@/state/tabs/tabs"

const P = (id, extra = {}) => ({
  id,
  path: `/work/${id}`,
  node: null,
  name: id.toUpperCase(),
  pinned: false,
  hidden: false,
  saved: false,
  exists: true,
  session_count: 3,
  running_count: 0,
  last_active: "2026-11-01T00:00:00",
  ...extra,
})

let server
const mountRail = () => mount(RailProjects, { global: { stubs: { teleport: true } } })
const projectRow = (w, id) => w.find(`[data-test="project-${id}"]`)
async function openMenu(w, id) {
  await projectRow(w, id)
    .find('[data-test="project-more"]')
    .trigger("click", { clientX: 10, clientY: 10 })
  return projectRow(w, id).find('[data-test="project-menu"]')
}

beforeAll(() => loadView(DirectoryPicker))
beforeEach(() => {
  setActivePinia(createPinia())
  vi.clearAllMocks()
  localStorage.removeItem("kt.rail.projects.expanded")
  server = {
    projects: [
      P("pinned", { pinned: true, saved: true }),
      P("busy", { running_count: 2, above: "shop" }),
      P("gone", { exists: false }),
      P("far", { node: "worker-1", above: "worker-1" }),
    ],
    unassigned: { session_count: 5, running_count: 0, last_active: null },
  }
  api.projects.list.mockImplementation(async ({ includeHidden }) => {
    const list = structuredClone(server)
    if (!includeHidden) list.projects = list.projects.filter((p) => !p.hidden)
    return list
  })
  api.projects.getSessionOrder.mockResolvedValue({ order: [] })
  api.projects.update.mockImplementation(async (id, patch) => ({
    ...server.projects.find((p) => p.id === id),
    ...patch,
  }))
  api.sessions.list.mockResolvedValue({
    sessions: [
      { name: "live_s", title: "Live one", last_active: "2026-11-01T00:00:00" },
      { name: "old_s", title: "Old one", on_node: "worker-2" },
    ],
    total: 14,
  })
  api.sessions.listOpen.mockResolvedValue([])
})
afterEach(() => {
  vi.useRealTimers()
  document.documentElement.style.zoom = ""
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe("RailProjects: list", () => {
  it("shows projects in server order with counts and tooltips, without a No project row", async () => {
    const w = mountRail()
    await flushPromises()
    expect(api.projects.list).toHaveBeenCalledWith({ includeHidden: false })
    const names = w.findAll('[data-test="project-name"]').map((n) => n.text())
    expect(names).toEqual(["PINNED", "BUSY", "GONE", "FAR"])
    expect(projectRow(w, "busy").find('[data-test="project-above"]').text()).toBe("shop")
    // Its machine stands there already.
    expect(projectRow(w, "far").find('[data-test="project-above"]').exists()).toBe(false)
    expect(projectRow(w, "pinned").find('[data-test="project-pinned"]').exists()).toBe(true)
    expect(projectRow(w, "busy").find('[data-test="project-running"]').text()).toBe("2")
    expect(projectRow(w, "pinned").find('[data-test="project-running"]').exists()).toBe(false)
    expect(projectRow(w, "busy").find('[data-test="project-count"]').text()).toBe("3")
    expect(projectRow(w, "far").find('[data-test="project-row"]').attributes("title")).toContain(
      "/work/far",
    )
    expect(projectRow(w, "far").find('[data-test="project-row"]').attributes("title")).toContain(
      "lab.rail.projects.onNode",
    )
    expect(projectRow(w, "gone").find('[data-test="project-row"]').attributes("title")).toContain(
      "lab.rail.projects.missing",
    )

    expect(w.find('[data-test="projects-none"]').exists()).toBe(false)
    w.unmount()
  })

  it("says that it loads, and that it could not, with a way to try again", async () => {
    api.projects.list.mockRejectedValueOnce(new Error("no answer"))
    const w = mountRail()
    expect(w.find('[data-test="loading-line"]').text()).toBe("common.loading")
    await flushPromises()
    expect(w.find('[data-test="loading-line"]').exists()).toBe(false)
    expect(w.find('[data-test="projects-error"]').text()).toContain("no answer")
    await w.find('[data-test="projects-error"] button').trigger("click")
    await flushPromises()
    expect(w.find('[data-test="projects-error"]').exists()).toBe(false)
    expect(projectRow(w, "busy").exists()).toBe(true)
    w.unmount()
  })

  it("leaves out the No project row when no session is unassigned, and shows a hint with Add folder when empty", async () => {
    server = { projects: [], unassigned: { session_count: 0, running_count: 0, last_active: null } }
    const w = mountRail()
    await flushPromises()
    expect(w.find('[data-test="projects-none"]').exists()).toBe(false)
    expect(w.find('[data-test="projects-empty"]').exists()).toBe(true)
    api.projects.add.mockResolvedValueOnce(P("new", { saved: true }))
    await w.find('[data-test="projects-empty-add"]').trigger("click")
    await w.find('[data-test="picker-pick"]').trigger("click")
    await flushPromises()
    expect(api.projects.add).toHaveBeenCalledWith({ path: "/work/new", node: null, name: null })
    w.unmount()
  })

  it("re-reads when a running session begins, but not for one a Gem lives in", async () => {
    const w = mountRail()
    await flushPromises()
    const calls = api.projects.list.mock.calls.length
    const conversations = useConversationsStore()
    conversations.rows = [{ id: "c1", saved_name: "live_s", is_live: true, runtime_id: "rt1" }]
    await flushPromises()
    expect(api.projects.list.mock.calls.length).toBe(calls + 1)
    const kept_by = { kind: "gem", id: "ruby" }
    conversations.rows = [
      ...conversations.rows,
      { id: "c2", saved_name: "ruby_1", is_live: true, runtime_id: "rt2", kept_by },
    ]
    await flushPromises()
    expect(api.projects.list.mock.calls.length).toBe(calls + 1)
    w.unmount()
  })
})

describe("RailProjects: a project's sessions", () => {
  it("expands to its sessions, marks live ones, and opens both kinds", async () => {
    const w = mountRail()
    await flushPromises()
    const conversations = useConversationsStore()
    conversations.rows = [
      {
        id: "c1",
        saved_name: "live_s",
        is_live: true,
        runtime_id: "rt1",
        config_name: "Live",
        type: "creature",
      },
    ]
    await flushPromises()
    expect(projectRow(w, "busy").find('[data-test="project-sessions"]').exists()).toBe(false)
    await projectRow(w, "busy").find('[data-test="project-row"]').trigger("click")
    await flushPromises()
    expect(api.sessions.list).toHaveBeenCalledWith(expect.objectContaining({ project: "busy" }))
    const live = projectRow(w, "busy").find('[data-test="project-session-live_s"]')
    const old = projectRow(w, "busy").find('[data-test="project-session-old_s"]')
    expect(live.text()).toContain("Live one")
    expect(live.find('[data-test="project-session-running"]').exists()).toBe(true)
    expect(old.find('[data-test="project-session-running"]').exists()).toBe(false)

    const tabs = useTabsStore()
    const openSurface = vi.spyOn(tabs, "openSurface").mockResolvedValue()
    const createSession = vi.spyOn(tabs, "createSession").mockResolvedValue("rt2")
    await live.trigger("click")
    await flushPromises()
    expect(openSurface).toHaveBeenCalledWith("rt1", "chat", {
      config_name: "Live",
      type: "creature",
    })
    await old.trigger("click")
    await flushPromises()
    expect(createSession).toHaveBeenCalledWith({
      kind: "resume",
      sessionName: "old_s",
      attachMode: "chat",
      onNode: "worker-2",
    })

    createSession.mockRejectedValueOnce(new Error("nope"))
    await old.trigger("click")
    await flushPromises()
    expect(messages.error.mock.lastCall[0].message).toBe("sessions.resumeFailed")

    expect(projectRow(w, "busy").find('[data-test="project-show-all"]').exists()).toBe(false)
    expect(JSON.parse(localStorage.getItem("kt.rail.projects.expanded"))).toEqual(["busy"])

    await projectRow(w, "busy").find('[data-test="project-row"]').trigger("click")
    expect(projectRow(w, "busy").find('[data-test="project-sessions"]').exists()).toBe(false)
    w.unmount()
  })

  // A project in which a team of another computer works would be called empty.
  it("says that a team of another project works in it, and opens that", async () => {
    api.sessions.list.mockResolvedValue({ sessions: [], total: 0 })
    const w = mountRail()
    await flushPromises()
    const far = projectRow(w, "far")
    await far.find('[data-test="project-row"]').trigger("click")
    await flushPromises()
    expect(far.find('[data-test="project-sessions-empty"]').exists()).toBe(true)

    const conversations = useConversationsStore()
    const team = { id: "c1", saved_name: "team_s", is_live: true, runtime_id: "rt1" }
    const row = { ...team, config_name: "Team", project: { id: "busy" }, also_in: ["far"] }
    api.sessions.listOpen.mockResolvedValue([row])
    await conversations.fetchAll({ force: true })
    await flushPromises()
    expect(far.find('[data-test="project-sessions-empty"]').exists()).toBe(false)
    expect(far.find('[data-test="project-session-team_s"]').exists()).toBe(false)
    const openSurface = vi.spyOn(conversations, "openSurface").mockResolvedValue("rt1")
    await far.find('[data-test="team-here-team_s"]').trigger("click")
    expect(openSurface).toHaveBeenCalledWith(expect.objectContaining({ id: "c1" }), "chat")
    w.unmount()
  })

  it("does not name a team there whose session is in its list, by the name of any part", async () => {
    const parts = [{ name: "home_s" }, { name: "team_s" }]
    api.sessions.list.mockResolvedValue({ sessions: [{ name: "home_s", parts }], total: 1 })
    const w = mountRail()
    await flushPromises()
    const team = { id: "c1", saved_name: "team_s", is_live: true, runtime_id: "rt1" }
    api.sessions.listOpen.mockResolvedValue([
      { ...team, project: { id: "busy" }, also_in: ["far"] },
    ])
    await useConversationsStore().fetchAll({ force: true })
    const far = projectRow(w, "far")
    await far.find('[data-test="project-row"]').trigger("click")
    await flushPromises()
    expect(far.find('[data-test="teams-here"]').exists()).toBe(false)
    expect(far.find('[data-test="project-session-home_s"]').exists()).toBe(true)
    expect(far.find('[data-test="project-session-team_s"]').exists()).toBe(false)
    w.unmount()
  })

  it("reloads the lists of rows left expanded, after a reload and after the cache is cleared", async () => {
    localStorage.setItem("kt.rail.projects.expanded", JSON.stringify(["busy"]))
    setActivePinia(createPinia())
    const w = mountRail()
    await flushPromises()
    expect(api.sessions.list).toHaveBeenCalledWith(expect.objectContaining({ project: "busy" }))
    expect(projectRow(w, "busy").find('[data-test="project-session-old_s"]').exists()).toBe(true)
    api.projects.add.mockResolvedValueOnce(P("new", { saved: true }))
    await w.find('[data-test="projects-add"]').trigger("click")
    await w.find('[data-test="picker-pick"]').trigger("click")
    await flushPromises()
    expect(api.sessions.list).toHaveBeenCalledTimes(2)
    expect(projectRow(w, "busy").find('[data-test="project-session-old_s"]').exists()).toBe(true)
    w.unmount()
  })

  it("reopens a stopped-but-open conversation through the Running list's path", async () => {
    const w = mountRail()
    await flushPromises()
    const conversations = useConversationsStore()
    const row = {
      id: "c2",
      conversation_id: "c2",
      saved_name: "old_s",
      is_live: false,
      runtime_id: null,
      config_name: "Old",
    }
    conversations.rows = [row]
    const openSurface = vi.spyOn(conversations, "openSurface").mockResolvedValue("rt3")
    await projectRow(w, "busy").find('[data-test="project-row"]').trigger("click")
    await flushPromises()
    await projectRow(w, "busy").find('[data-test="project-session-old_s"]').trigger("click")
    await flushPromises()
    expect(openSurface).toHaveBeenCalledWith(
      expect.objectContaining({ saved_name: "old_s" }),
      "chat",
    )
    w.unmount()
  })
})

describe("RailProjects: a saved session's context menu", () => {
  const sessionRow = (w, name) => w.find(`[data-test="project-session-${name}"]`)
  const menu = (w) => w.find('[data-test="session-menu"]')
  const deleteButton = (w) => menu(w).find('[data-test="session-action-delete"]')
  async function expand(w, id = "busy") {
    await projectRow(w, id).find('[data-test="project-row"]').trigger("click")
    await flushPromises()
  }

  it("opens an in-page menu with Delete on right-click", async () => {
    const w = mountRail()
    await flushPromises()
    await expand(w)
    const event = new window.MouseEvent("contextmenu", {
      bubbles: true,
      cancelable: true,
      clientX: 10,
      clientY: 10,
    })
    sessionRow(w, "old_s").element.dispatchEvent(event)
    await flushPromises()
    expect(event.defaultPrevented).toBe(true)
    expect(menu(w).exists()).toBe(true)
    expect(deleteButton(w).exists()).toBe(true)
    expect(deleteButton(w).text()).toBe("common.delete")
    w.unmount()
  })

  it("pins a session on top and puts it away, with a way back beside the hidden projects", async () => {
    const w = mountRail()
    await flushPromises()
    await expand(w)
    const choose = async (action, marks) => {
      api.sessions.setMarks.mockResolvedValueOnce({ pinned: [], hidden: [], ...marks })
      await sessionRow(w, "old_s").trigger("contextmenu", { clientX: 10, clientY: 10 })
      await menu(w).find(`[data-test="session-action-${action}"]`).trigger("click")
      await flushPromises()
    }
    const names = () =>
      w
        .findAll('[data-test^="project-session-"][data-test$="_s"]')
        .map((r) => r.attributes("data-test"))
    expect(names()).toEqual(["project-session-live_s", "project-session-old_s"])
    await choose("pin", { pinned: ["old_s"] })
    expect(api.sessions.setMarks).toHaveBeenLastCalledWith(["old_s"], { pinned: true })
    expect(names()).toEqual(["project-session-old_s", "project-session-live_s"])
    await choose("hide", { hidden: ["old_s"] })
    expect(sessionRow(w, "old_s").exists()).toBe(false)
    useProjectsStore().includeHidden = true
    await flushPromises()
    expect(sessionRow(w, "old_s").exists()).toBe(true)
    w.unmount()
  })

  it("deletes nothing when the confirmation is cancelled", async () => {
    const w = mountRail()
    await flushPromises()
    await expand(w)
    await sessionRow(w, "old_s").trigger("contextmenu", { clientX: 10, clientY: 10 })
    messages.confirm.mockRejectedValueOnce(new Error("cancel"))
    await deleteButton(w).trigger("click")
    await vi.dynamicImportSettled()
    await flushPromises()
    expect(api.sessions.delete).not.toHaveBeenCalled()
    expect(messages.success).not.toHaveBeenCalled()
    expect(sessionRow(w, "old_s").exists()).toBe(true)
    w.unmount()
  })

  it("deletes the session by its saved name and drops the row", async () => {
    const w = mountRail()
    await flushPromises()
    await expand(w)
    const before = useProjectsStore().sessions.busy.rows.length
    api.projects.list.mockImplementation(async () => ({
      projects: [P("pinned", { pinned: true, saved: true }), P("busy", { session_count: 1 })],
      unassigned: { session_count: 5, running_count: 0, last_active: null },
    }))
    api.sessions.list.mockImplementation(async ({ project }) => ({
      sessions: project === "busy" ? [{ name: "live_s", title: "Live one" }] : [],
      total: 1,
    }))
    api.sessions.delete.mockResolvedValueOnce({})
    messages.confirm.mockResolvedValueOnce("confirm")
    await sessionRow(w, "old_s").trigger("contextmenu", { clientX: 10, clientY: 10 })
    await deleteButton(w).trigger("click")
    await vi.dynamicImportSettled()
    await flushPromises()
    expect(api.sessions.delete).toHaveBeenCalledExactlyOnceWith("old_s", { artifacts: false })
    expect(messages.confirm).toHaveBeenCalledWith(
      expect.objectContaining({
        props: expect.objectContaining({ sessions: [expect.objectContaining({ name: "old_s" })] }),
      }),
      "common.delete",
      expect.objectContaining({ type: "warning" }),
    )
    expect(messages.success).toHaveBeenCalledWith("sessions.deleted")
    expect(useProjectsStore().sessions.busy.rows).toHaveLength(before - 1)
    expect(useProjectsStore().byId("busy").session_count).toBe(1)
    expect(useSessionDeleteStore().completed).toEqual({ names: ["old_s"] })
    expect(sessionRow(w, "old_s").exists()).toBe(false)
    w.unmount()
  })

  it("drops the deleted row before the project list refresh lands", async () => {
    const w = mountRail()
    await flushPromises()
    await expand(w)
    let resolveRefresh
    const refresh = new Promise((resolve) => {
      resolveRefresh = resolve
    })
    api.projects.list.mockImplementation(async () => {
      await refresh
      return {
        projects: [P("pinned", { pinned: true, saved: true }), P("busy")],
        unassigned: { session_count: 5, running_count: 0, last_active: null },
      }
    })
    api.sessions.delete.mockResolvedValueOnce({})
    messages.confirm.mockResolvedValueOnce("confirm")
    await sessionRow(w, "old_s").trigger("contextmenu", { clientX: 10, clientY: 10 })
    await deleteButton(w).trigger("click")
    await vi.dynamicImportSettled()
    await flushPromises()
    expect(api.sessions.delete).toHaveBeenCalledExactlyOnceWith("old_s", { artifacts: false })
    expect(sessionRow(w, "old_s").exists()).toBe(false)
    expect(useProjectsStore().sessions.busy.rows.map((r) => r.name)).toEqual(["live_s"])
    resolveRefresh()
    await flushPromises()
    w.unmount()
  })

  it("reports a failed delete and keeps the row", async () => {
    const w = mountRail()
    await flushPromises()
    await expand(w)
    api.sessions.delete.mockRejectedValueOnce({ response: { data: { detail: "locked" } } })
    messages.confirm.mockResolvedValueOnce("confirm")
    await sessionRow(w, "old_s").trigger("contextmenu", { clientX: 10, clientY: 10 })
    await deleteButton(w).trigger("click")
    await vi.dynamicImportSettled()
    await flushPromises()
    expect(messages.error).toHaveBeenCalledWith(expect.stringContaining("sessions.deleteFailed"))
    expect(messages.error).toHaveBeenLastCalledWith(
      expect.stringContaining("sessions.deleteFailed"),
    )
    expect(messages.success).not.toHaveBeenCalled()
    expect(useSessionDeleteStore().completed).toBeNull()
    expect(sessionRow(w, "old_s").exists()).toBe(true)
    expect(useProjectsStore().sessions.busy.rows).toHaveLength(2)
    w.unmount()
  })

  it("uses the system menu in the Tauri shell and deletes from its choice", async () => {
    const w = mountRail()
    await flushPromises()
    await expand(w)
    nativeMenuSupported.mockReturnValueOnce(true)
    showNativeMenu.mockResolvedValueOnce(true)
    await sessionRow(w, "old_s").trigger("contextmenu", { clientX: 10, clientY: 10 })
    await flushPromises()
    expect(menu(w).exists()).toBe(false)
    const [items, choose] = showNativeMenu.mock.calls.at(-1)
    expect(items.map(({ id }) => id)).toEqual(["pin", "hide", "delete"])
    api.sessions.delete.mockResolvedValueOnce({})
    messages.confirm.mockResolvedValueOnce("confirm")
    choose("delete")
    await vi.dynamicImportSettled()
    await flushPromises()
    expect(api.sessions.delete).toHaveBeenCalledExactlyOnceWith("old_s", { artifacts: false })
    expect(messages.success).toHaveBeenCalledWith("sessions.deleted")
    w.unmount()
  })
})

describe("RailProjects: actions", () => {
  it("renames project and saved session names inline and updates the cache", async () => {
    api.sessions.setTitle.mockResolvedValue({})
    api.sessions.list.mockResolvedValue({
      sessions: [{ name: "saved.kohakutr", title: "Saved", project_id: "demo" }],
    })
    server.projects = [P("demo")]
    const w = mountRail()
    await flushPromises()
    expect(w.find(".i-carbon-chevron-down, .i-carbon-chevron-right").exists()).toBe(false)
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] })
    const toggle = vi.spyOn(useProjectsStore(), "toggleExpanded")
    await w.get('[data-test="project-name"]').trigger("click", { detail: 1 })
    await w.get('[data-test="project-name"]').trigger("click", { detail: 2 })
    await w.get('[data-test="project-name"]').trigger("dblclick")
    await vi.advanceTimersByTimeAsync(100)
    expect(toggle).not.toHaveBeenCalled()
    expect(w.get('[data-test="project-row"]').attributes("draggable"), "project edit drag").toBe(
      "false",
    )
    await w.get("input").setValue("Renamed project")
    await w.get("input").trigger("keydown", { key: "Enter" })
    await flushPromises()
    expect(api.projects.update).toHaveBeenCalledWith("demo", { name: "Renamed project" })
    expect(w.get('[data-test="project-name"]').text()).toBe("Renamed project")
    await w.get('[data-test="project-name"]').trigger("click", { detail: 1 })
    expect(toggle).not.toHaveBeenCalled()
    await vi.advanceTimersByTimeAsync(99)
    expect(toggle).not.toHaveBeenCalled()
    await vi.advanceTimersByTimeAsync(1)
    expect(toggle).toHaveBeenCalledExactlyOnceWith("demo")
    await w.get('[data-test="project-row"]').trigger("click")
    expect(toggle).toHaveBeenCalledTimes(2)
    await w.get('[data-test="project-row"] > span.shrink-0').trigger("click")
    expect(toggle).toHaveBeenCalledTimes(3)
    vi.useRealTimers()
    await flushPromises()
    const saved = w.get('[data-test="project-session-saved.kohakutr"]')
    vi.spyOn(useTabsStore(), "createSession").mockReturnValueOnce(new Promise(() => {}))
    await saved.get(".text-warm-700").trigger("click")
    await saved.get(".text-warm-700").trigger("click", { detail: 2 })
    expect(saved.get("button").attributes("disabled")).toBeUndefined()
    await saved.get(".text-warm-700").trigger("dblclick")
    expect(saved.attributes("draggable"), "saved edit drag").toBe("false")
    await saved.get("input").setValue("New title")
    await saved.get("input").trigger("blur")
    await flushPromises()
    expect(api.sessions.setTitle).toHaveBeenCalledExactlyOnceWith("saved.kohakutr", "New title")
    expect(useProjectsStore().sessions.demo.rows[0].title).toBe("New title")
    expect(saved.text()).toContain("New title")
    w.unmount()
  })

  it("anchors the keyboard more button above the compact drawer and flips a row menu at the pointer", async () => {
    const w = mount(RailProjects, {
      attachTo: document.body,
      global: { stubs: { teleport: true } },
    })
    await flushPromises()
    document.documentElement.style.zoom = "1.5"
    vi.stubGlobal("innerHeight", 600)
    const row = projectRow(w, "busy")
    expect(row.get('[data-test="project-row"]').classes()).toContain("relative")
    const more = row.get('[data-test="project-more"]')
    vi.spyOn(more.element, "getBoundingClientRect").mockReturnValue(new DOMRect(400, 128, 20, 18))
    vi.spyOn(HTMLElement.prototype, "offsetWidth", "get").mockImplementation(function () {
      return this.dataset.test === "project-menu" ? 200 : 0
    })
    vi.spyOn(HTMLElement.prototype, "offsetHeight", "get").mockImplementation(function () {
      return this.dataset.test === "project-menu" ? 120 : 0
    })
    nativeMenuSupported.mockReturnValueOnce(true)
    showNativeMenu.mockResolvedValueOnce(false)
    await more.trigger("click", { clientX: 0, clientY: 0 })
    await flushPromises()
    expect(showNativeMenu).toHaveBeenCalledOnce()
    const menu = row.get('[data-test="project-menu"]')
    expect(menu.element.parentElement.classList.contains("z-[60]")).toBe(true)
    expect(menu.element.style.left).toBe("80px")
    expect(menu.element.style.top).toBe("100px")
    expect(
      menu.element.dispatchEvent(
        new MouseEvent("contextmenu", { bubbles: true, cancelable: true }),
      ),
    ).toBe(false)
    await row
      .get('[data-test="project-row"]')
      .trigger("contextmenu", { clientX: 150, clientY: 570 })
    const atPointer = row.get('[data-test="project-menu"]')
    expect(atPointer.element.style.left).toBe("100px")
    expect(atPointer.element.style.top).toBe("260px")
    const escape = new KeyboardEvent("keydown", { key: "Escape", cancelable: true })
    window.dispatchEvent(escape)
    await flushPromises()
    expect(escape.defaultPrevented).toBe(true)
    expect(row.find('[data-test="project-menu"]').exists()).toBe(false)
    w.unmount()
  })

  it("starts a new session in the folder and on its machine, unless one is gone or away", async () => {
    const w = mountRail()
    await flushPromises()
    let menu = await openMenu(w, "busy")
    await menu.find('[data-test="project-action-new-session"]').trigger("click")
    await vi.dynamicImportSettled()
    expect(w.find('[data-test="new-dialog"]').attributes("data-pwd")).toBe("/work/busy")
    await w.find('[data-test="new-dialog"]').trigger("click")
    expect(w.find('[data-test="new-dialog"]').exists()).toBe(false)

    useClusterStore().connected = ["worker-1"]
    menu = await openMenu(w, "far")
    await menu.find('[data-test="project-action-new-session"]').trigger("click")
    const { pwd, node } = w.find('[data-test="new-dialog"]').element.dataset
    expect([pwd, node]).toEqual(["/work/far", "worker-1"])
    await w.find('[data-test="new-dialog"]').trigger("click")

    useClusterStore().connected = []
    for (const id of ["gone", "far"]) {
      menu = await openMenu(w, id)
      const item = menu.find('[data-test="project-action-new-session"]')
      expect(item.element.disabled).toBe(true)
      expect(item.attributes("title")).toBe(
        id === "gone" ? "lab.rail.projects.newHereMissing" : "machine.away",
      )
      await item.trigger("click")
      expect(w.find('[data-test="new-dialog"]').exists()).toBe(false)
    }
    w.unmount()
  })

  it("pins, renames, hides, forgets (saved only) and opens History from the menu", async () => {
    const w = mountRail()
    await flushPromises()
    let menu = await openMenu(w, "busy")
    expect(menu.find('[data-test="project-action-forget"]').exists()).toBe(false)
    await menu.find('[data-test="project-action-pin"]').trigger("click")
    expect(api.projects.update).toHaveBeenCalledWith("busy", { pinned: true })
    expect(w.findAll('[data-test="project-name"]').map((n) => n.text())[0]).toBe("BUSY")
    await flushPromises()

    messages.prompt.mockResolvedValueOnce({ value: "Renamed" })
    menu = await openMenu(w, "busy")
    await menu.find('[data-test="project-action-rename"]').trigger("click")
    await flushPromises()
    expect(messages.prompt.mock.calls[0][2]).toMatchObject({ inputValue: "BUSY" })
    expect(api.projects.update).toHaveBeenCalledWith("busy", { name: "Renamed" })

    messages.prompt.mockRejectedValueOnce(new Error("cancel"))
    menu = await openMenu(w, "busy")
    await menu.find('[data-test="project-action-rename"]').trigger("click")
    await flushPromises()
    expect(api.projects.update).toHaveBeenCalledTimes(2)

    menu = await openMenu(w, "pinned")
    await menu.find('[data-test="project-action-unpin"]').trigger("click")
    expect(api.projects.update).toHaveBeenLastCalledWith("pinned", { pinned: false })
    await flushPromises()

    menu = await openMenu(w, "pinned")
    api.projects.forget.mockResolvedValueOnce({ status: "forgotten", id: "pinned" })
    await menu.find('[data-test="project-action-forget"]').trigger("click")
    expect(api.projects.forget).toHaveBeenCalledWith("pinned")
    await flushPromises()

    menu = await openMenu(w, "gone")
    server.projects = server.projects.map((p) => (p.id === "gone" ? { ...p, hidden: true } : p))
    await menu.find('[data-test="project-action-hide"]').trigger("click")
    expect(projectRow(w, "gone").exists()).toBe(false)
    expect(api.projects.update).toHaveBeenLastCalledWith("gone", { hidden: true })
    await flushPromises()

    menu = await openMenu(w, "far")
    await menu.find('[data-test="project-action-open-history"]').trigger("click")
    expect(useTabsStore().byId["saved-sessions"].project).toBe("far")
    w.unmount()
  })

  it("shows hidden projects on request, with Unhide on them", async () => {
    server.projects.push(P("secret", { hidden: true }))
    const w = mountRail()
    await flushPromises()
    expect(projectRow(w, "secret").exists()).toBe(false)
    await w.find('[data-test="projects-show-hidden"]').trigger("click")
    await flushPromises()
    expect(api.projects.list).toHaveBeenLastCalledWith({ includeHidden: true })
    expect(projectRow(w, "secret").exists()).toBe(true)
    expect(projectRow(w, "busy").find('[data-test="project-unhide"]').exists()).toBe(false)
    const menu = await openMenu(w, "secret")
    expect(menu.find('[data-test="project-action-unhide"]').exists()).toBe(true)
    await projectRow(w, "secret").find('[data-test="project-unhide"]').trigger("click")
    expect(api.projects.update).toHaveBeenCalledWith("secret", { hidden: false })
    w.unmount()
  })

  it("rolls a refused edit back and says so", async () => {
    const w = mountRail()
    await flushPromises()
    let refuse
    api.projects.update.mockReturnValueOnce(new Promise((_, reject) => (refuse = reject)))
    const menu = await openMenu(w, "busy")
    await menu.find('[data-test="project-action-hide"]').trigger("click")
    expect(projectRow(w, "busy").exists()).toBe(false)
    refuse(new Error("locked"))
    await flushPromises()
    expect(projectRow(w, "busy").exists()).toBe(true)
    expect(messages.error).toHaveBeenCalledWith("lab.rail.projects.editFailed")
    w.unmount()
  })
})
