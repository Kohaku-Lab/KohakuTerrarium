import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { inject } from "vue"

const api = vi.hoisted(() => ({
  workspaceAPI: { get: vi.fn(), open: vi.fn(), close: vi.fn() },
  starterAPI: { list: vi.fn(async () => []), preview: vi.fn() },
  packagesAPI: { list: vi.fn(async () => []) },
}))
vi.mock("@/features/studio/store/api", () => api)
vi.mock("element-plus", () => ({ ElMessage: { error: vi.fn(), success: vi.fn() } }))
vi.mock("@/platform/i18n/i18n", () => ({
  useI18n: () => ({ t: (k, p) => (p ? `${k}:${JSON.stringify(p)}` : k) }),
}))
vi.mock("@/features/studio/store/useStudioNav", () => ({ STUDIO_NAV_INJECT_KEY: "kt.studioNav" }))
vi.mock("@/features/studio/pages/StudioCreaturePage.vue", () => ({
  default: {
    props: ["creatureNameProp"],
    setup() {
      return { nav: inject("kt.studioNav") }
    },
    template:
      "<button data-test='creature-page' :data-name='creatureNameProp' @click=\"nav.openModule('tools', 'echo')\" />",
  },
}))
vi.mock("@/features/studio/pages/StudioModulePage.vue", () => ({
  default: {
    props: ["moduleKindProp", "moduleNameProp"],
    setup() {
      return { nav: inject("kt.studioNav") }
    },
    template:
      "<button data-test='module-page' :data-kind='moduleKindProp' :data-name='moduleNameProp' @click='nav.openHome()' />",
  },
}))
vi.mock("@/features/studio/app/create/StudioCreate.vue", () => ({
  default: {
    props: ["kind", "starter", "mode"],
    template: "<div data-test='create' :data-kind='kind' :data-mode='mode' />",
  },
}))

import StudioApp from "./StudioApp.vue"
import {
  _resetStudioRouteForTests,
  goOnStudio,
  goStudio,
  useStudioRoute,
} from "@/state/tabs/useStudioRoute"
import { useStudioWorkspace } from "./useStudioWorkspace"

const SUMMARY = (root, extra = {}) => ({
  root,
  ref_prefix: null,
  is_project: false,
  creatures: [],
  modules: {},
  ...extra,
})
const conflict = () => Object.assign(new Error("no workspace"), { status: 409 })

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  _resetStudioRouteForTests()
  for (const fn of Object.values(api.workspaceAPI)) fn.mockReset()
})

describe("StudioApp", () => {
  it("opens the local project when nothing is open or remembered, then shows the overview", async () => {
    api.workspaceAPI.get.mockRejectedValue(conflict())
    api.workspaceAPI.open.mockResolvedValue(
      SUMMARY("/home/u/.kohakuterrarium/project", { ref_prefix: "@", is_project: true }),
    )
    const w = mount(StudioApp)
    expect(w.find("[data-test='studio-opening']").exists()).toBe(true)
    await flushPromises()
    expect(api.workspaceAPI.open).toHaveBeenCalledWith("@", { unlessOpen: true })
    expect(w.find("[data-test='studio-overview']").exists()).toBe(true)
  })

  it("keeps the workspace the server already has open", async () => {
    api.workspaceAPI.open.mockImplementation(async (_, { unlessOpen }) =>
      SUMMARY(unlessOpen ? "/work" : "/other"),
    )
    const w = mount(StudioApp)
    await flushPromises()
    expect(w.find("[data-test='studio-overview']").text()).toContain("/work")
  })

  it("falls back to the local project when the remembered folder is gone, and forgets it", async () => {
    localStorage.setItem("kt.studio.workspace", JSON.stringify("/gone"))
    localStorage.setItem("kt.studio.route", JSON.stringify({ view: "creature", name: "old" }))
    _resetStudioRouteForTests()
    api.workspaceAPI.get.mockRejectedValue(conflict())
    api.workspaceAPI.open.mockImplementation(async (p) => {
      if (p === "/gone") throw new Error("not found")
      return SUMMARY("/proj", { ref_prefix: "@", is_project: true })
    })
    const w = mount(StudioApp)
    await flushPromises()
    expect(api.workspaceAPI.open.mock.calls.map((c) => c[0])).toEqual(["/gone", "@"])
    expect(JSON.parse(localStorage.getItem("kt.studio.workspace"))).toBe("@")
    expect(w.find("[data-test='studio-overview']").exists()).toBe(true)
  })

  /** A server that keeps one folder open and answers when the test says so. */
  function slowServer({ gone = [] } = {}) {
    const server = { open: null, waiting: [] }
    const reached = (act) =>
      new Promise((done, fail) => {
        server.waiting.push(() => {
          try {
            done(act())
          } catch (err) {
            fail(err)
          }
        })
      })
    api.workspaceAPI.get.mockImplementation(async () => {
      if (!server.open) throw conflict()
      return SUMMARY(server.open)
    })
    api.workspaceAPI.open.mockImplementation((path, { unlessOpen = false } = {}) =>
      reached(() => {
        if (unlessOpen && server.open) return SUMMARY(server.open)
        if (gone.includes(path)) throw new Error("not found")
        server.open = path === "@" ? "/proj" : path
        return SUMMARY(server.open, { is_project: path === "@" })
      }),
    )
    /** Let the request that is number `i` of the waiting ones reach the server and answer. */
    server.answer = async (i = 0) => {
      server.waiting.splice(i, 1)[0]()
      await flushPromises()
    }
    return server
  }

  it.each([
    ["the project, asked first", "@", [0, 0]],
    ["the project, asked last", "@", [1, 0]],
    ["a folder that is gone, asked last", "/gone", [1, 0]],
  ])("keeps the folder the user picks while Studio opens %s", async (_name, own, order) => {
    localStorage.setItem("kt.studio.workspace", JSON.stringify(own))
    _resetStudioRouteForTests()
    const server = slowServer({ gone: ["/gone"] })
    const w = mount(StudioApp)
    await flushPromises()
    const picked = useStudioWorkspace().openWorkspace("/picked")
    await flushPromises()
    for (const i of order) await server.answer(i)
    await picked
    expect(server.waiting).toEqual([])
    expect(server.open).toBe("/picked")
    expect(w.find("[data-test='studio-overview']").text()).toContain("/picked")
    expect(JSON.parse(localStorage.getItem("kt.studio.workspace"))).toBe("/picked")
  })

  it("says why when even the local project cannot open, and retries", async () => {
    api.workspaceAPI.get.mockRejectedValue(conflict())
    api.workspaceAPI.open.mockRejectedValueOnce(new Error("disk full"))
    const w = mount(StudioApp)
    await flushPromises()
    expect(w.text()).toContain("disk full")
    api.workspaceAPI.open.mockResolvedValue(SUMMARY("/proj", { is_project: true, ref_prefix: "@" }))
    await w.find("[data-test='studio-retry']").trigger("click")
    await flushPromises()
    expect(w.find("[data-test='studio-overview']").exists()).toBe(true)
  })

  it("routes between the overview, editors and the create flow, and editors navigate through it", async () => {
    api.workspaceAPI.open.mockResolvedValue(SUMMARY("/work"))
    const w = mount(StudioApp)
    await flushPromises()
    goStudio({ view: "creature", name: "alpha" })
    await flushPromises()
    expect(w.find("[data-test='creature-page']").attributes("data-name")).toBe("alpha")
    await w.find("[data-test='creature-page']").trigger("click")
    expect(useStudioRoute().route.value).toEqual({ view: "module", kind: "tools", name: "echo" })
    expect(w.find("[data-test='module-page']").attributes("data-kind")).toBe("tools")
    await w.find("[data-test='module-page']").trigger("click")
    expect(w.find("[data-test='studio-overview']").exists()).toBe(true)
    goStudio({ view: "new", kind: "creatures", mode: "fork" })
    await flushPromises()
    expect(w.find("[data-test='create']").attributes("data-mode")).toBe("fork")
    expect(JSON.parse(localStorage.getItem("kt.studio.route"))).toEqual({
      view: "new",
      kind: "creatures",
      mode: "fork",
    })
  })

  it("keeps the page while what is open goes on under another name", async () => {
    api.workspaceAPI.open.mockResolvedValue(SUMMARY("/work"))
    const w = mount(StudioApp)
    await flushPromises()
    const page = () => w.find("[data-test='creature-page']")
    goStudio({ view: "creature", name: "new-creature" })
    await flushPromises()
    const first = page().element
    goOnStudio({ view: "creature", name: "tea" })
    await flushPromises()
    expect(page().attributes("data-name")).toBe("tea")
    goStudio({ view: "creature", name: "tea" })
    await flushPromises()
    expect(page().element).toBe(first)
    // The next one that is new has the name the first one had.
    goStudio({ view: "creature", name: "new-creature" })
    await flushPromises()
    expect(page().element).not.toBe(first)
  })

  it("normalizes routes that name nothing back to the overview", () => {
    goStudio({ view: "creature" })
    expect(useStudioRoute().route.value).toEqual({ view: "overview" })
    goStudio({ view: "module", kind: "tools" })
    expect(useStudioRoute().route.value).toEqual({ view: "overview" })
    goStudio({ view: "elsewhere" })
    expect(useStudioRoute().route.value).toEqual({ view: "overview" })
  })
})
