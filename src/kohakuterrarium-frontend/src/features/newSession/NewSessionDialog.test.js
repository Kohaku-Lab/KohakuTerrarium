import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"

const createSession = vi.hoisted(() => vi.fn())
const openTab = vi.hoisted(() => vi.fn())

vi.mock("@/platform/api/api", () => ({
  configAPI: {
    beforeStart: vi.fn(),
    getServerInfo: vi.fn(),
    listCreatures: vi.fn(),
    listTerrariums: vi.fn(),
  },
  projectsAPI: { list: vi.fn() },
  settingsAPI: { getUIPrefs: vi.fn(), updateUIPrefs: vi.fn().mockResolvedValue({ values: {} }) },
}))
vi.mock("@/state/tabs/tabs", () => ({
  useTabsStore: () => ({ createSession, openTab }),
}))
vi.mock("@/platform/i18n/i18n", () => ({
  useI18n: () => ({ t: (k) => k, describe: (row) => row.description }),
}))
vi.mock("@/features/newSession/randomName", () => ({
  randomNameFor: (kind) => `random-${kind}`,
}))
vi.mock("@/design/dialog/DirectoryPickerDialog.vue", () => ({
  default: {
    name: "DirectoryPickerDialog",
    props: ["modelValue", "initialPath"],
    emits: ["pick"],
    template: `<button v-if="modelValue" type="button" data-test="pick-folder" @click="$emit('pick', '/browsed')">{{ initialPath }}</button>`,
  },
}))
vi.mock("@/state/places/placesApi", () => ({
  placesAPI: { list: vi.fn().mockResolvedValue({ places: [], callers: [] }) },
}))

import { configAPI, projectsAPI } from "@/platform/api/api"
import { _resetUIPrefsForTests } from "@/platform/prefs/uiPrefs"
import { useClusterStore } from "@/state/machines/cluster"
import { rememberWorkdir } from "@/state/newSession/lastWorkdir"
import GoneLine from "@/features/newSession/GoneLine.vue"
import { rememberConfig } from "@/state/newSession/lastConfig"
import NewSessionDialog from "./NewSessionDialog.vue"

const row = (name, kind = "creatures") => ({ name, path: `@pkg/${kind}/${name}` })
const deferred = () => {
  let resolve
  let reject
  const promise = new Promise((yes, no) => {
    resolve = yes
    reject = no
  })
  return { promise, resolve, reject }
}
const submit = (w) => w.find('[data-test="new-submit"]')
const pwdInput = (w) => w.find('[data-test="new-pwd-input"]')
const machines = (...names) =>
  useClusterStore().$patch({
    mode: "lab-host",
    sites: names.map((nodeId) => ({ nodeId, isHost: nodeId === "_host" })),
  })
/** Choose a machine in "Where it works". */
async function goTo(w, machine) {
  const line = w.get('[data-test="works-at-open"]')
  if (line.attributes("aria-expanded") === "false") await line.trigger("click")
  await w.get(`[data-test="place-${machine === "_host" ? "here" : machine}"]`).trigger("click")
}
const configInput = (w) => w.find('[data-test="new-config-path-input"]')

beforeEach(() => {
  localStorage.clear()
  _resetUIPrefsForTests()
  setActivePinia(createPinia())
  machines("_host", "worker-1", "worker-2")
  configAPI.beforeStart.mockReset().mockResolvedValue({ description: "", wakes_at: null })
  configAPI.getServerInfo.mockReset().mockResolvedValue({ cwd: "/host" })
  configAPI.listCreatures.mockReset().mockResolvedValue([row("general")])
  configAPI.listTerrariums.mockReset().mockResolvedValue([row("swe_team", "terrariums")])
  projectsAPI.list.mockReset().mockResolvedValue({ projects: [] })
  createSession.mockReset().mockResolvedValue("sid")
  openTab.mockReset()
})

afterEach(() => {
  document.body.innerHTML = ""
})

describe("NewSessionDialog: creature", () => {
  it("starts in the account's own folder where the host gives one", async () => {
    configAPI.getServerInfo.mockResolvedValue({ cwd: "/host", workdir: "/data/users/1/work" })
    const w = mount(NewSessionDialog, { attachTo: document.body })
    await flushPromises()
    expect(pwdInput(w).element.value).toBe("/data/users/1/work")
    w.unmount()
  })

  it("begins with another creature when the one last started was deleted, and says so", async () => {
    const path = "/p/creatures/clerk"
    rememberConfig("_host", { kind: "creature", configPath: path })
    configAPI.beforeStart.mockRejectedValue({ response: { status: 404 } })
    let w = mount(NewSessionDialog, { attachTo: document.body })
    await flushPromises()
    expect(configInput(w).element.value).toBe(row("general").path)
    expect(w.getComponent(GoneLine).props()).toEqual({ path, now: row("general").path })
    w.unmount()
    // One that was given is not exchanged for another.
    w = mount(NewSessionDialog, {
      attachTo: document.body,
      props: { initialConfig: path },
    })
    await flushPromises()
    expect(w.getComponent(GoneLine).props()).toEqual({ path, now: path })
    expect(w.get("[data-test=new-submit]").element.disabled).toBe(true)
    w.unmount()
  })

  it("starts a catalog creature on the default machine in its working directory", async () => {
    const w = mount(NewSessionDialog, { attachTo: document.body })
    await flushPromises()
    expect(configAPI.listCreatures).toHaveBeenCalledWith({ onNode: "_host" })
    expect(configAPI.getServerInfo).toHaveBeenCalledWith({ onNode: "_host" })
    expect(pwdInput(w).element.value).toBe("/host")
    // The machine decides whose folders are meant, so it is chosen first.
    const where = w.get('[data-test="works-at-open"]').element
    expect(where.compareDocumentPosition(pwdInput(w).element)).toBe(4)
    expect(submit(w).element.disabled).toBe(true)
    await w.find('[data-test="add-config-general"]').trigger("click")
    expect(submit(w).element.disabled).toBe(false)
    await submit(w).trigger("click")
    await flushPromises()
    expect(w.find('[data-test="new-open-chat"]').attributes("aria-checked")).toBe("true")
    expect(createSession).toHaveBeenCalledWith({
      kind: "creature",
      configPath: "@pkg/creatures/general",
      pwd: "/host",
      name: "random-creature",
      nameSuggested: true,
      attachMode: "chat",
      onNode: "_host",
    })
    expect(w.emitted("started")).toEqual([[{ id: "sid", opened: true }]])
    expect(w.emitted("close")).toHaveLength(1)
    w.unmount()
  })

  it("asks only for name, machine and folder of a given creature, and starts it when submitted", async () => {
    configAPI.beforeStart.mockResolvedValue({
      description: "Put the CSV files there.",
      wakes_at: 1,
    })
    const w = mount(NewSessionDialog, {
      props: { initialConfig: "/my/creature", initialName: "alice", initialAttachMode: "chat" },
      attachTo: document.body,
    })
    await flushPromises()
    expect(createSession).not.toHaveBeenCalled()
    expect(w.text()).toContain("Put the CSV files there.")
    expect(w.text()).toContain("lab.new.wakes")
    expect(configInput(w).exists()).toBe(false)
    expect(w.find('[data-test="new-open-chat"]').exists()).toBe(false)
    await submit(w).trigger("click")
    await flushPromises()
    expect(createSession).toHaveBeenCalledWith(
      expect.objectContaining({ configPath: "/my/creature", name: "alice", attachMode: "chat" }),
    )
    expect(w.emitted("started")).toEqual([[{ id: "sid", opened: true }]])
    w.unmount()
  })

  it("re-reads the catalog and directory of a new machine and drops the old choice", async () => {
    configAPI.listCreatures
      .mockResolvedValueOnce([row("host-only")])
      .mockResolvedValueOnce([row("worker-only")])
    configAPI.getServerInfo
      .mockResolvedValueOnce({ cwd: "/host" })
      .mockResolvedValueOnce({ cwd: "/worker" })
    const w = mount(NewSessionDialog, { attachTo: document.body })
    await flushPromises()
    await w.find('[data-test="add-config-host-only"]').trigger("click")
    await goTo(w, "worker-1")
    expect(submit(w).element.disabled).toBe(true)
    await flushPromises()
    expect(configAPI.listCreatures).toHaveBeenLastCalledWith({ onNode: "worker-1" })
    expect(configAPI.getServerInfo).toHaveBeenLastCalledWith({ onNode: "worker-1" })
    expect(w.text()).toContain("worker-only")
    expect(w.text()).not.toContain("host-only")
    expect(pwdInput(w).element.value).toBe("/worker")
    expect(configInput(w).element.value).toBe("")
    w.unmount()
  })

  it.each(["success", "failure"])(
    "ignores an older machine's catalog %s and directory",
    async (outcome) => {
      const oldCatalog = deferred()
      const oldDirectory = deferred()
      configAPI.listCreatures
        .mockReturnValueOnce(oldCatalog.promise)
        .mockResolvedValueOnce([row("worker-only")])
      configAPI.getServerInfo
        .mockReturnValueOnce(oldDirectory.promise)
        .mockResolvedValueOnce({ cwd: "/worker" })
      const w = mount(NewSessionDialog, { attachTo: document.body })
      await goTo(w, "worker-1")
      await flushPromises()
      if (outcome === "success") oldCatalog.resolve([row("stale-host")])
      else oldCatalog.reject(new Error("stale failure"))
      oldDirectory.resolve({ cwd: "/stale-host" })
      await flushPromises()
      expect(w.text()).toContain("worker-only")
      expect(w.text()).not.toContain("stale")
      expect(pwdInput(w).element.value).toBe("/worker")
      w.unmount()
    },
  )

  it("asks for a machine and sends nothing when the machine goes away", async () => {
    const w = mount(NewSessionDialog, { attachTo: document.body })
    await flushPromises()
    await goTo(w, "worker-1")
    await flushPromises()
    await w.find('[data-test="add-config-general"]').trigger("click")
    expect(submit(w).element.disabled).toBe(false)
    configAPI.listCreatures.mockClear()
    configAPI.getServerInfo.mockClear()
    machines("_host", "worker-2")
    await flushPromises()
    expect(configAPI.listCreatures).not.toHaveBeenCalled()
    expect(configAPI.getServerInfo).not.toHaveBeenCalled()
    expect(w.find('[role="alert"]').text()).toBe("Select a machine to run on.")
    expect(w.get('[data-test="works-at-open"]').text()).toBe("site.select")
    expect(submit(w).element.disabled).toBe(true)
    await goTo(w, "_host")
    await flushPromises()
    expect(pwdInput(w).element.value).toBe("/host")
    w.unmount()
  })

  it("filters and picks visible projects in the working-directory combobox", async () => {
    projectsAPI.list.mockResolvedValue({
      projects: [
        { id: "p1", name: "Zeta", path: "/zeta", node: null, pinned: true },
        { id: "p2", name: "Beta [Dev]", path: "/worker-team", node: "worker-1", pinned: true },
        { id: "p3", name: "Gamma", path: "/work/gamma-folder", node: "_host" },
        { id: "p4", name: "Alpha", path: "/alpha", node: null },
        { id: "p5", name: "Hidden", path: "/hidden", node: null, hidden: true },
      ],
    })
    const w = mount(NewSessionDialog, { props: { initialPwd: "/alpha" }, attachTo: document.body })
    const input = pwdInput(w)
    const options = () => w.findAll('[role="listbox"] [role="option"]')
    const choices = () =>
      options().map((option) => option.get("[title]:last-child").attributes("title"))
    const key = (key) => input.trigger("keydown", { key })
    const hostPaths = ["/zeta", "/work/gamma-folder", "/alpha"]

    await flushPromises()
    expect(projectsAPI.list).toHaveBeenCalledWith()
    expect(input.attributes("role")).toBe("combobox")
    expect(configInput(w).attributes("role")).toBeUndefined()
    expect(input.element.value).toBe("/alpha")
    await input.trigger("focus")
    expect(choices()).toEqual(hostPaths)
    expect(options()[2].attributes("aria-selected")).toBe("true")
    await input.setValue("")
    expect(choices()).toEqual(hostPaths)
    await key("ArrowUp")
    await key("ArrowDown")
    await key("Enter")
    expect(input.element.value).toBe("/zeta")
    expect(input.attributes("aria-expanded")).toBe("false")

    await input.setValue("^ALP|FOLDER$")
    expect(choices()).toEqual(["/work/gamma-folder", "/alpha"])
    await options()[0].trigger("click")
    expect(input.element.value).toBe("/work/gamma-folder")
    await input.trigger("click")
    await key("Escape")
    expect(input.attributes("aria-expanded")).toBe("false")
    expect(w.emitted("close")).toBeUndefined()

    await goTo(w, "worker-1")
    expect(input.element.value).toBe("/work/gamma-folder")
    await input.setValue("[DEV")
    expect(choices()).toEqual(["/worker-team"])
    await key("ArrowDown")
    await key("Enter")
    expect(input.element.value).toBe("/worker-team")
    await goTo(w, "worker-2")
    await input.trigger("focus")
    expect(choices()).toEqual([])
    expect(w.find('[role="listbox"]').exists()).toBe(false)
    expect(w.find('[role="status"]').exists()).toBe(false)
    expect(input.attributes("aria-expanded")).toBe("false")
    await input.setValue("/nonexistent-path")
    expect(w.find('[role="listbox"]').exists()).toBe(false)
    expect(input.attributes("aria-expanded")).toBe("false")
    expect(w.find('[data-test="new-pwd-projects-toggle"]').exists()).toBe(false)
    await goTo(w, "_host")
    const toggle = w.get('[data-test="new-pwd-projects-toggle"]')
    expect(toggle.attributes("aria-label")).toBe("lab.new.projectList")
    expect(toggle.attributes("title")).toBe("lab.new.projectList")
    await input.setValue("/no-match-anywhere")
    expect(w.find('[role="listbox"]').exists()).toBe(false)
    expect(input.attributes("aria-expanded")).toBe("false")
    await toggle.trigger("click")
    expect(choices()).toEqual(hostPaths)
    expect(input.attributes("aria-expanded")).toBe("true")
    expect(toggle.attributes("aria-expanded")).toBe("true")
    await options()[0].trigger("click")
    expect(input.element.value).toBe("/zeta")
    expect(input.attributes("aria-expanded")).toBe("false")
    expect(w.find('[role="listbox"]').exists()).toBe(false)
    await input.setValue("/no-match-anywhere-2")
    expect(w.find('[role="listbox"]').exists()).toBe(false)
    await toggle.trigger("click")
    expect(choices()).toEqual(hostPaths)
    expect(input.attributes("aria-expanded")).toBe("true")
    await toggle.trigger("click")
    expect(w.find('[role="listbox"]').exists()).toBe(false)
    expect(input.attributes("aria-expanded")).toBe("false")
    await goTo(w, "worker-2")
    await input.setValue("")
    expect(w.find('[role="listbox"]').exists()).toBe(false)
    expect(input.attributes("aria-expanded")).toBe("false")
    await w.get('[data-test="new-pwd-browse"]').trigger("click")
    expect(input.attributes("aria-expanded")).toBe("false")
    expect(w.get('[data-test="pick-folder"]').text()).toBe("")
    await w.get('[data-test="pick-folder"]').trigger("click")
    expect(pwdInput(w).element.value).toBe("/browsed")
    await pwdInput(w).setValue("/typed")
    await w.get('[data-test="add-config-general"]').trigger("click")
    await submit(w).trigger("click")
    await flushPromises()
    expect(createSession).toHaveBeenCalledWith(
      expect.objectContaining({ pwd: "/typed", onNode: "worker-2" }),
    )
    w.unmount()
  })

  it("keeps a typed working directory when the machine changes", async () => {
    configAPI.getServerInfo
      .mockResolvedValueOnce({ cwd: "/host" })
      .mockResolvedValueOnce({ cwd: "/worker" })
    const w = mount(NewSessionDialog, { attachTo: document.body })
    await flushPromises()
    await pwdInput(w).setValue("/my/project")
    await goTo(w, "worker-1")
    await flushPromises()
    expect(configAPI.getServerInfo).toHaveBeenLastCalledWith({ onNode: "worker-1" })
    expect(pwdInput(w).element.value).toBe("/my/project")
    w.unmount()
  })
})

describe("NewSessionDialog: what was started last", () => {
  const open = async (props = {}) => {
    const w = mount(NewSessionDialog, { props, attachTo: document.body })
    await flushPromises()
    return w
  }
  const start = async (w, path) => {
    if (path) await pwdInput(w).setValue(path)
    await w.find('[data-test="add-config-general"]').trigger("click")
    await submit(w).trigger("click")
    await flushPromises()
  }

  it("has the creature of the last session chosen, on its machine and for its kind", async () => {
    let w = await open()
    expect(submit(w).element.disabled).toBe(true)
    await start(w, "/work/app")
    w.unmount()

    w = await open()
    await submit(w).trigger("click")
    await flushPromises()
    const again = { configPath: "@pkg/creatures/general", pwd: "/work/app" }
    expect(createSession).toHaveBeenCalledTimes(2)
    expect(createSession).toHaveBeenLastCalledWith(expect.objectContaining(again))
    w.unmount()

    w = await open()
    await goTo(w, "worker-1")
    await flushPromises()
    expect(submit(w).element.disabled).toBe(true)
    w.unmount()
    w = await open({ mode: "terrarium" })
    expect(submit(w).element.disabled).toBe(true)
    w.unmount()
  })

  it("offers the folder of the last started session, and a given folder still wins", async () => {
    let w = await open()
    expect(pwdInput(w).element.value).toBe("/host")
    await start(w, " /work/app ")
    w.unmount()

    w = await open()
    expect(pwdInput(w).element.value).toBe("/work/app")
    await start(w)
    expect(createSession).toHaveBeenLastCalledWith(expect.objectContaining({ pwd: "/work/app" }))
    w.unmount()

    w = await open({ initialPwd: "/project" })
    expect(pwdInput(w).element.value).toBe("/project")
    await start(w)
    w.unmount()

    w = await open({ mode: "terrarium" })
    expect(pwdInput(w).element.value).toBe("/project")
    w.unmount()
  })

  it("starts in the folder open in VS Code, whatever was used last, but not on another machine", async () => {
    window.ktEditor = { folder: "/code/shop" }
    try {
      rememberWorkdir("_host", "/work/app")
      const w = mount(NewSessionDialog, { attachTo: document.body })
      await flushPromises()
      expect(pwdInput(w).element.value).toBe("/code/shop")
      await goTo(w, "worker-1")
      await flushPromises()
      expect(pwdInput(w).element.value).toBe("/host")
      w.unmount()
    } finally {
      delete window.ktEditor
    }
  })

  it("does not remember a folder that was only typed or that failed to start", async () => {
    let w = await open()
    await pwdInput(w).setValue("/typed")
    w.unmount()
    createSession.mockRejectedValueOnce(new Error("Working directory does not exist: /gone"))
    w = await open()
    expect(pwdInput(w).element.value).toBe("/host")
    await start(w, "/gone")
    expect(w.find('[data-test="new-error"]').text()).toContain("/gone")
    w.unmount()
    w = await open()
    expect(pwdInput(w).element.value).toBe("/host")
    w.unmount()
  })

  it("still reports a started session when the browser cannot store the folder", async () => {
    const w = await open()
    const full = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new DOMException("full", "QuotaExceededError")
    })
    await start(w, "/work/app")
    full.mockRestore()
    expect(w.emitted("started")).toEqual([[{ id: "sid", opened: true }]])
    expect(w.emitted("close")).toHaveLength(1)
    expect(w.find('[data-test="new-error"]').exists()).toBe(false)
    w.unmount()
  })

  it("switches to the new machine's own folder and falls back to its default", async () => {
    configAPI.getServerInfo.mockImplementation(async ({ onNode }) => ({
      cwd: `/default/${onNode}`,
    }))
    let w = await open()
    await goTo(w, "worker-1")
    await flushPromises()
    await start(w, "/srv/app")
    w.unmount()

    w = await open()
    expect(pwdInput(w).element.value).toBe("/default/_host")
    await goTo(w, "worker-1")
    await flushPromises()
    expect(pwdInput(w).element.value).toBe("/srv/app")
    await goTo(w, "worker-2")
    await flushPromises()
    expect(pwdInput(w).element.value).toBe("/default/worker-2")
    w.unmount()
  })

  it("begins where the last session worked, wherever that one was started", async () => {
    let w = await open()
    await start(w, "/work/app")
    w.unmount()

    const answer = deferred()
    configAPI.getServerInfo.mockReturnValue(answer.promise)
    w = await open()
    expect(pwdInput(w).element.value).toBe("/work/app")
    answer.resolve({ cwd: "/host", last_workdir: "/work/from-the-terminal" })
    await flushPromises()
    expect(pwdInput(w).element.value).toBe("/work/from-the-terminal")
    w.unmount()
  })

  it("lets a path replace the folder that arrives while the field is in use", async () => {
    const host = deferred()
    configAPI.getServerInfo.mockReturnValue(host.promise)
    const w = mount(NewSessionDialog, { attachTo: document.body })
    const field = pwdInput(w).element
    field.focus()
    host.resolve({ cwd: "/host" })
    await flushPromises()
    expect(field.value.slice(field.selectionStart, field.selectionEnd)).toBe("/host")
    field.setRangeText("/pasted", field.selectionStart, field.selectionEnd, "end")
    await pwdInput(w).trigger("input")
    expect(field.value).toBe("/pasted")
    expect(field.selectionStart).toBe(field.selectionEnd)
    w.unmount()
  })

  it("is not overwritten by another machine's late default", async () => {
    let w = await open()
    await goTo(w, "worker-1")
    await flushPromises()
    await start(w, "/srv/app")
    w.unmount()

    const late = deferred()
    configAPI.getServerInfo.mockReset().mockReturnValueOnce(late.promise)
    w = mount(NewSessionDialog, { attachTo: document.body })
    await goTo(w, "worker-1")
    late.resolve({ cwd: "/late-host" })
    await flushPromises()
    expect(pwdInput(w).element.value).toBe("/srv/app")
    w.unmount()
  })
})

describe("NewSessionDialog: terrarium", () => {
  it("starts a recipe on this server or on a worker", async () => {
    const w = mount(NewSessionDialog, { props: { mode: "terrarium" }, attachTo: document.body })
    await flushPromises()
    expect(configAPI.listTerrariums).toHaveBeenCalled()
    await w.find('[data-test="add-config-swe_team"]').trigger("click")
    expect(submit(w).element.disabled).toBe(false)
    await goTo(w, "worker-1")
    await flushPromises()
    await w.find('[data-test="add-config-swe_team"]').trigger("click")
    expect(submit(w).element.disabled).toBe(false)
    await submit(w).trigger("click")
    await flushPromises()
    expect(createSession).toHaveBeenCalledWith(
      expect.objectContaining({
        kind: "terrarium",
        configPath: "@pkg/terrariums/swe_team",
        name: "random-terrarium",
        onNode: "worker-1",
      }),
    )
    w.unmount()
  })

  it("switching mode clears the choice and re-rolls an untouched name", async () => {
    const w = mount(NewSessionDialog, { attachTo: document.body })
    await flushPromises()
    await w.find('[data-test="add-config-general"]').trigger("click")
    await w.find('[data-test="new-mode-terrarium"]').trigger("click")
    await flushPromises()
    expect(configInput(w).element.value).toBe("")
    expect(w.find('[data-test="new-name"]').attributes("placeholder")).toBe("random-terrarium")
    w.unmount()
  })
})

describe("NewSessionDialog: surroundings", () => {
  it("starts without opening a tab when silent, and shows a failure in place", async () => {
    createSession.mockRejectedValueOnce({ response: { data: { detail: "config is broken" } } })
    const w = mount(NewSessionDialog, { props: { silent: true }, attachTo: document.body })
    await flushPromises()
    expect(w.find('[data-test="new-open-chat"]').exists()).toBe(false)
    await w.find('[data-test="add-config-general"]').trigger("click")
    await submit(w).trigger("click")
    await flushPromises()
    expect(createSession).toHaveBeenCalledWith(expect.objectContaining({ attachMode: "none" }))
    expect(w.find('[data-test="new-error"]').text()).toBe("config is broken")
    expect(w.emitted("close")).toBeUndefined()
    w.unmount()
  })

  it("sends resume to History, and closes on Esc", async () => {
    const w = mount(NewSessionDialog, { attachTo: document.body })
    await w.find('[data-test="new-history"]').trigger("click")
    expect(openTab).toHaveBeenCalledWith({ kind: "saved-sessions", id: "saved-sessions" })
    expect(w.emitted("close")).toHaveLength(1)
    window.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }))
    expect(w.emitted("close")).toHaveLength(2)
    w.unmount()
  })
})
