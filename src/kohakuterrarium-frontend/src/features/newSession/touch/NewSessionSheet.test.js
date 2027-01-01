import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

const createSession = vi.hoisted(() => vi.fn())
const leave = vi.hoisted(() => vi.fn())
const cluster = vi.hoisted(() => ({
  isCluster: false,
  showPickers: false,
  sites: [],
  workerSites: [],
}))
vi.mock("@/platform/api/api", () => ({
  configAPI: {
    beforeStart: vi.fn(async () => ({})),
    getServerInfo: vi.fn(),
    listCreatures: vi.fn(),
    listTerrariums: vi.fn(),
  },
  filesAPI: { browseDirectories: vi.fn(), makeFolder: vi.fn() },
  projectsAPI: { list: vi.fn() },
  sessionAPI: { list: vi.fn() },
  settingsAPI: { getUIPrefs: vi.fn(), updateUIPrefs: vi.fn().mockResolvedValue({ values: {} }) },
}))
vi.mock("@/state/tabs/tabs", () => ({ useTabsStore: () => ({ createSession }) }))
vi.mock("@/state/machines/cluster", () => ({
  readsRunning: () => {},
  useClusterStore: () => cluster,
}))
vi.mock("@/features/newSession/randomName", () => ({ randomNameFor: () => "amber-tide" }))
vi.mock("@/platform/navigation/useBackClose", () => ({ useBackClose: vi.fn() }))
vi.mock("@/platform/navigation/useOpeningTap", () => ({ useOpeningTap: () => () => {} }))
const setupApi = vi.hoisted(() => ({
  installs: vi.fn(),
  stopInstall: vi.fn(async () => ({ installs: [] })),
  view: vi.fn(async () => ({ audience: "owner", installs: [] })),
}))
vi.mock("@/state/setup/setupApi", () => ({ setupAPI: setupApi }))
vi.mock("@/state/newSession/firstMessage", () => ({ leaveFirstMessage: leave }))

import { configAPI, filesAPI, projectsAPI, sessionAPI } from "@/platform/api/api"
import { _resetDensityForTests, useDensity } from "@/platform/device/useDensity"
import { _resetUIPrefsForTests } from "@/platform/prefs/uiPrefs"

import { useAuthStore } from "@/platform/hosts/auth"
import FolderSheet from "@/features/files/choosing/FolderSheet.vue"
import WaitsFor from "@/features/setup/installs/WaitsFor.vue"
import { setup } from "@/state/setup/state"
import NewSessionSheet from "./NewSessionSheet.vue"

const $ = (id) => document.querySelector(`[data-test='${id}']`)
const box = () => $("new-session-sheet").querySelector("textarea")
const send = () => $("new-session-sheet").querySelector(".kt-chat-composer__primary")
// Vue ignores a click in the millisecond in which its listener was attached.
const click = async (el) => {
  await new Promise((done) => setTimeout(done, 2))
  el.click()
  await flushPromises()
}
async function type(el, value) {
  el.value = value
  el.dispatchEvent(new Event("input"))
  await flushPromises()
}
let w
async function open(props = {}) {
  w = mount(NewSessionSheet, { props, attachTo: document.body })
  await flushPromises()
}

beforeEach(() => {
  localStorage.clear()
  _resetUIPrefsForTests()
  setActivePinia(createPinia())
  createSession.mockReset().mockResolvedValue("sid")
  leave.mockReset()
  configAPI.getServerInfo.mockReset().mockResolvedValue({ cwd: "/srv/home" })
  configAPI.listCreatures
    .mockReset()
    .mockResolvedValue([{ name: "general", path: "@b/creatures/general", description: "Any task" }])
  configAPI.listTerrariums
    .mockReset()
    .mockResolvedValue([{ name: "swe", path: "@b/terrariums/swe" }])
  projectsAPI.list
    .mockReset()
    .mockResolvedValue({ projects: [{ id: "p", name: "Docs", path: "/docs" }] })
  sessionAPI.list
    .mockReset()
    .mockResolvedValue({ sessions: [{ config_path: "@b/creatures/coder", config_type: "agent" }] })
  filesAPI.browseDirectories
    .mockReset()
    .mockImplementation(async (path) =>
      path
        ? { current: { path }, parent: "/srv", directories: [{ name: "app", path: `${path}/app` }] }
        : { roots: [{ name: "srv", path: "/srv" }] },
    )
})
afterEach(() => {
  w?.unmount()
  document.body.innerHTML = ""
})

describe("the phone's New session sheet", () => {
  it("starts the last used creature in the last used folder with what was typed", async () => {
    await open()
    expect($("new-who-coder").getAttribute("aria-pressed")).toBe("true")
    expect($("new-where-home").getAttribute("aria-pressed")).toBe("true")
    await type(box(), "tidy the names")
    expect($("new-empty")).toBeNull()
    await click(send())
    expect(createSession).toHaveBeenCalledWith({
      kind: "creature",
      configPath: "@b/creatures/coder",
      pwd: "/srv/home",
      name: "amber-tide",
      nameSuggested: true,
      attachMode: "chat",
      onNode: "_host",
    })
    expect(leave).toHaveBeenCalledWith(
      "sid",
      expect.objectContaining({ text: "tidy the names", attachments: [] }),
    )
    expect(w.emitted("started")).toEqual([[{ id: "sid", opened: true }]])
    expect(w.emitted("close")).toHaveLength(1)
    w.unmount()
    await open()
    expect(box().value).toBe("tidy the names")
    leave.mock.calls[0][1].onTaken()
    w.unmount()
    await open()
    expect(box().value).toBe("")
  })

  it("asks for the folder of the first session, and hands its message over", async () => {
    const waiting = [{ id: "kt-biome", name: "kt-biome", state: "installing", text: "…" }]
    setupApi.installs.mockResolvedValue({ installs: waiting })
    setup.view = { installs: waiting }
    localStorage.setItem("kt.newSession.workdir", JSON.stringify({ _host: "/last" }))
    const begin = {
      practice: "/kt/practice",
      message: "Look around",
      waits: "kt-biome",
      waiting: WaitsFor,
    }
    await open({ initialConfig: "@kt-biome/creatures/general", begin })
    await vi.dynamicImportSettled()
    await flushPromises()
    expect($("new-session-sheet").textContent).toContain("Docs")
    await click($("new-practice"))
    await click($("new-empty"))
    expect(createSession, "its package is not here yet").not.toHaveBeenCalled()
    setup.view = { installs: [] }
    await flushPromises()
    await click($("new-empty"))
    expect(createSession).toHaveBeenCalledWith(expect.objectContaining({ pwd: "/kt/practice" }))
    expect(leave).toHaveBeenCalledWith("sid", { text: "Look around", send: false })
    w.unmount()
    // Who only tried has not worked there: another window does not begin with that folder.
    await open()
    await type(box(), "real work")
    await click(send())
    expect(createSession.mock.calls.at(-1)[0].pwd).not.toBe("/kt/practice")
    w.unmount()
    // Another creature waits for nothing, and stopping the package gives up beginning with this one.
    setup.view = { installs: waiting }
    await open({ initialConfig: "@kt-biome/creatures/general", begin })
    await click($("install-stop-kt-biome"))
    expect(w.emitted("close")).toHaveLength(1)
    w.unmount()
    setup.view = { installs: waiting }
    createSession.mockClear()
    await open({ initialConfig: "@kt-biome/creatures/general", begin })
    await click($("new-practice"))
    await click($("new-who-coder"))
    await click(send())
    expect(createSession.mock.calls[0][0].configPath).toBe("@b/creatures/coder")
  })

  it("starts at Enter from a real keyboard, not from one on the screen", async () => {
    const enter = async () => {
      box().dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", cancelable: true }))
      await flushPromises()
    }
    const pointer = { matches: true, addEventListener: vi.fn() }
    vi.stubGlobal("matchMedia", () => pointer)
    _resetDensityForTests()
    useDensity().setOverride("compact")
    await open()
    await type(box(), "look at it")
    await enter()
    expect(createSession).not.toHaveBeenCalled()
    pointer.matches = false
    pointer.addEventListener.mock.calls[0][1]()
    await flushPromises()
    await enter()
    expect(createSession).toHaveBeenCalledTimes(1)
    vi.unstubAllGlobals()
    _resetDensityForTests()
  })

  it("tells an account that installs nothing here whom to ask where no creature is", async () => {
    configAPI.listCreatures.mockResolvedValue([])
    useAuthStore().$patch({
      capabilitiesByHost: { _same_origin: { multi_user: { enabled: true } } },
      sameOriginUser: { id: 2, username: "tom", role: "user" },
    })
    await open()
    await click($("new-who-more"))
    await click($("new-kind-creature"))
    expect($("new-who-sheet").textContent).toContain("Ask the person who runs this server")
  })

  it("keeps the text over the pickers, a failed start and a closed sheet", async () => {
    await open()
    await type(box(), "a long thought")
    await click($("new-who-more"))
    expect($("new-session-sheet")).toBeNull()
    await click($("new-kind-terrarium"))
    await click($("new-pick-swe"))
    expect(box().value).toBe("a long thought")
    await click($("new-where-more"))
    await click($("new-dir-app"))
    await click($("new-folder-use"))
    createSession.mockRejectedValueOnce(new Error("no such folder"))
    await click(send())
    expect(createSession).toHaveBeenCalledWith(
      expect.objectContaining({
        kind: "terrarium",
        configPath: "@b/terrariums/swe",
        pwd: "/srv/home/app",
      }),
    )
    expect($("new-error").textContent).toContain("no such folder")
    expect(leave).not.toHaveBeenCalled()
    w.unmount()
    await open()
    expect(box().value).toBe("a long thought")
  })

  it("starts with files, chosen in a sheet of its own", async () => {
    await open()
    await type(box(), "see this")
    await click($("new-session-sheet").querySelector(".kt-chat-composer__action--attach"))
    const file = new File(["x"], "a.txt", { type: "text/plain" })
    const input = $("attach-input-file")
    Object.defineProperty(input, "files", { value: [file], configurable: true })
    input.dispatchEvent(new Event("change"))
    await flushPromises()
    expect($("attach-sheet")).toBeNull()
    await click(send())
    const [, message] = leave.mock.calls[0]
    expect(message.text).toBe("see this")
    expect(message.attachments.map((one) => one.name)).toEqual(["a.txt"])
  })

  it("starts without a message, under a name of the user's own", async () => {
    await open({ initialPwd: "/docs" })
    expect($("new-where-Docs").getAttribute("aria-pressed")).toBe("true")
    await click($("new-name-row"))
    await type($("new-name"), "evening")
    await click($("new-empty"))
    expect(createSession).toHaveBeenCalledWith(
      expect.objectContaining({ name: "evening", pwd: "/docs" }),
    )
  })

  it("on a fresh install offers the catalog, and takes a typed path as it is", async () => {
    sessionAPI.list.mockResolvedValue({ sessions: [] })
    await open()
    expect($("new-who-general").getAttribute("aria-pressed")).toBe("true")
    await click($("new-who-more"))
    await type($("new-who-search"), "gen")
    expect($("new-who-path")).toBeNull()
    await type($("new-who-search"), "@mine/creatures/x")
    await click($("new-who-path"))
    expect($("new-who-x").getAttribute("aria-pressed")).toBe("true")
  })

  it("shows the roots when the folder is gone, and says why one cannot be opened", async () => {
    filesAPI.browseDirectories.mockImplementation(async (path) => {
      if (path) throw new Error("not allowed")
      return { roots: [{ name: "srv", path: "/srv" }] }
    })
    await open()
    await click($("new-where-more"))
    expect($("new-dir-srv")).not.toBeNull()
    expect($("new-project-Docs")).not.toBeNull()
    await click($("new-dir-srv"))
    expect($("new-folder-error").textContent).toContain("not allowed")
  })

  it("keeps a path that is typed while the first folder is still being read", async () => {
    let answer
    filesAPI.browseDirectories.mockReturnValue(new Promise((done) => (answer = done)))
    w = mount(FolderSheet, { props: { initial: "/srv" }, attachTo: document.body })
    await flushPromises()
    await type($("new-folder-path"), "/srv/other")
    answer({ current: { path: "/srv", name: "srv" }, parent: "/", directories: [] })
    await flushPromises()
    await click($("new-folder-use"))
    expect(w.emitted("pick")).toEqual([["/srv/other"]])
  })

  it("makes a folder in the open one and goes into it", async () => {
    const made = []
    filesAPI.browseDirectories.mockImplementation(async (path) => {
      if (path !== "/srv" && !made.includes(path)) throw new Error("no such folder")
      return { current: { path }, parent: "/", directories: [] }
    })
    filesAPI.makeFolder.mockImplementation(async (path) => made.push(path))
    w = mount(FolderSheet, { props: { initial: "/srv" }, attachTo: document.body })
    await flushPromises()
    await click($("new-folder-new"))
    await type($("new-folder-name"), "recipes")
    await click($("new-folder-make"))
    await click($("new-folder-use"))
    expect(w.emitted("pick")).toEqual([["/srv/recipes"]])
  })

  it("looks into the folders of another machine", async () => {
    filesAPI.browseDirectories.mockImplementation(async (path, { node }) => {
      if (node !== "gpu-box") throw new Error("wrong machine")
      return path
        ? { current: { path }, parent: null, directories: [{ name: "data", path: `${path}/data` }] }
        : { roots: [{ name: "srv", path: "/srv" }] }
    })
    const sheet = mount(FolderSheet, { props: { node: "gpu-box" }, attachTo: document.body })
    await flushPromises()
    expect($("new-folder-sheet").textContent).toContain("gpu-box")
    await click($("new-dir-srv"))
    await click($("new-dir-data"))
    await click($("new-folder-use"))
    expect(sheet.emitted("pick")).toEqual([["/srv/data"]])
    sheet.unmount()
  })
})
