import { flushPromises, mount } from "@vue/test-utils"
import { ElMessageBox } from "element-plus"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/features/studio/store/api", () => ({
  creatureAPI: { copy: vi.fn() },
  moduleAPI: { copy: vi.fn() },
  workspaceAPI: { get: vi.fn() },
  starterAPI: { list: vi.fn(async () => []) },
  raiseAPI: { begin: vi.fn(), rename: vi.fn(async () => ({})) },
  deletedAPI: { put: vi.fn() },
}))

import StudioRailNav from "@/features/studio/app/rail/StudioRailNav.vue"
import StudioStart from "@/features/studio/start/StudioStart.vue"
import { creatureAPI, deletedAPI, raiseAPI, workspaceAPI } from "@/features/studio/store/api"
import api from "@/platform/api/api"
import { useStudioWorkspaceStore } from "@/features/studio/store/workspace"
import { useNotificationsStore } from "@/state/attention/notifications"
import { useTabsStore } from "@/state/tabs/tabs"
import { _resetStudioRouteForTests, goStudio, useStudioRoute } from "@/state/tabs/useStudioRoute"

const SUMMARY = {
  root: "/project",
  writable: true,
  is_project: true,
  creatures: [
    { name: "Post", folder: "post", path: "/project/creatures/post", lacks: [] },
    { name: "Twin", folder: "twin", path: "/project/creatures/twin", lacks: [] },
  ],
  terrariums: [{ name: "morning", path: "/project/terrariums/crew", members: ["post"] }],
  modules: { tools: [{ name: "echo", source: "workspace", users: ["post"] }] },
}
const WITHOUT = {
  ...SUMMARY,
  creatures: [{ ...SUMMARY.creatures[1], lacks: [{ kind: "creatures", name: "post" }] }],
}
const ROW = {
  id: "a1",
  kind: "creatures",
  name: "post",
  title: "Post",
  place: "/project/creatures/post",
  deleted_at: Date.now() / 1000,
  until: Date.now() / 1000 + 30 * 86400,
  bytes: 9,
}

// What the server answers about the deleted: the list, and who came back.
const shelf = { list: vi.fn(), restore: vi.fn() }
const answer = (calls) => (path) =>
  path in calls ? calls[path]().then((data) => ({ data })) : Promise.reject(new Error(path))
vi.spyOn(api, "get").mockImplementation(answer({ "/studio/deleted": shelf.list }))
vi.spyOn(api, "post").mockImplementation(answer({ "/studio/deleted/restore": shelf.restore }))

let on
beforeEach(() => {
  on?.unmount()
  document.body.innerHTML = ""
  setActivePinia(createPinia())
  localStorage.clear()
  _resetStudioRouteForTests()
  shelf.list.mockReset().mockResolvedValue({ items: [], bytes: 0, days: 30 })
  deletedAPI.put.mockReset().mockImplementation(async () => {
    workspaceAPI.get.mockResolvedValue(WITHOUT)
    shelf.list.mockResolvedValue({ items: [ROW], bytes: 9, days: 30 })
    return { aside: "a1", days: 30, users: { creatures: ["Twin"], teams: ["morning"], gems: [] } }
  })
  shelf.restore.mockReset().mockImplementation(async () => {
    workspaceAPI.get.mockResolvedValue(SUMMARY)
    shelf.list.mockResolvedValue({ items: [], bytes: 0, days: 30 })
    return { restored: [{ name: "post", was: "post", title: "Post" }], failed: [] }
  })
})

async function open(page, summary = SUMMARY) {
  const ws = useStudioWorkspaceStore()
  ws.summary = summary
  ws.root = summary.root
  workspaceAPI.get.mockResolvedValue(summary)
  on = mount(page, { attachTo: document.body })
  await flushPromises()
  return on
}
const entries = () => [...document.querySelectorAll("[role=menuitem]")]
async function choose(text) {
  entries()
    .find((one) => one.textContent.includes(text))
    .click()
  await flushPromises()
}
const at = (name) => on.find(`[data-test='${name}']`)

describe("deleting in Studio", () => {
  it("deletes at once, names who used it, marks these, and brings it back", async () => {
    await open(StudioStart)
    await at("studio-more-Post").trigger("click")
    await choose("Delete")
    expect(deletedAPI.put).toHaveBeenCalledWith({ kind: "creatures", name: "post" })
    expect(at("studio-creature-Post").exists()).toBe(false)
    expect(at("studio-creature-Twin").text()).toContain("Missing: post")
    const [notice] = useNotificationsStore().toasts
    expect(notice.body).toContain("Twin, morning")

    await at("studio-deleted-open").trigger("click")
    expect(at("studio-deleted-post").text()).toContain("30 days left")
    notice.actions[0].run()
    await flushPromises()
    expect(at("studio-creature-Post").exists()).toBe(true)
    expect(at("studio-deleted").exists()).toBe(false)
    expect(useNotificationsStore().toasts).toEqual([])
  })

  it("opens the menu of a team and a part with a right click, by the folder's name", async () => {
    await open(StudioStart)
    for (const [card, sent] of [
      ["studio-terrarium-morning", { kind: "teams", name: "crew" }],
      ["studio-module-tools-echo", { kind: "tools", name: "echo" }],
    ]) {
      await at(card).trigger("contextmenu")
      await choose("Delete")
      expect(deletedAPI.put).toHaveBeenLastCalledWith(sent)
      useStudioWorkspaceStore().summary = SUMMARY
      await flushPromises()
    }
  })

  it("opens, copies and renames from the menu, by the folder's name", async () => {
    await open(StudioRailNav)
    const act = async (row, text) => {
      await at(row).trigger("contextmenu")
      await choose(text)
    }
    await act("studio-rail-terrarium-morning", "Open")
    expect(useStudioRoute().route.value).toEqual({ view: "team", name: "crew" })
    creatureAPI.copy.mockResolvedValue({ name: "post-2", root: "/project" })
    await act("studio-rail-creature-Post", "Copy")
    expect(creatureAPI.copy).toHaveBeenCalledWith("post")
    expect(useStudioRoute().route.value).toEqual({ view: "creature", name: "post-2" })
    vi.spyOn(ElMessageBox, "prompt").mockResolvedValue({ value: "Night" })
    await act("studio-rail-terrarium-morning", "Rename")
    expect(raiseAPI.rename).toHaveBeenCalledWith({ of: "teams", name: "crew" }, "Night")
  })

  it("leaves the page of what is deleted in the rail, and no other", async () => {
    await open(StudioRailNav)
    goStudio({ view: "creature", name: "twin" })
    await at("studio-rail-more-Post").trigger("click")
    await choose("Delete")
    expect(useStudioRoute().route.value.name).toBe("twin")
    await at("studio-rail-creature-Twin").trigger("contextmenu")
    await choose("Delete")
    expect(useStudioRoute().route.value.view).toBe("overview")
  })

  it("leads to the package that brought it, and changes nothing where the user may only read", async () => {
    await open(StudioStart, { ...SUMMARY, package: { name: "kt-biome", linked: false } })
    await at("studio-more-Post").trigger("click")
    expect(entries().map((one) => one.textContent.trim())).not.toContain("Delete")
    await choose("kt-biome")
    expect(useTabsStore().activeTab).toMatchObject({ kind: "catalog", view: "installed" })
    on.unmount()
    await open(StudioStart, { ...SUMMARY, is_project: false, writable: false })
    await at("studio-creature-Post").trigger("contextmenu")
    const offered = entries().map((one) => one.textContent.trim())
    expect(offered).toContain("Make a copy of my own")
    expect(offered).not.toContain("Delete")
    expect(offered).not.toContain("Rename…")
    expect(deletedAPI.put).not.toHaveBeenCalled()
  })

  it("asks beforehand only where deleted things are not kept", async () => {
    shelf.list.mockResolvedValue({ items: [], bytes: 0, days: 0 })
    const asked = vi.spyOn(ElMessageBox, "confirm").mockRejectedValue("cancel")
    await open(StudioStart)
    await at("studio-more-Post").trigger("click")
    await choose("Delete")
    expect(asked).toHaveBeenCalledTimes(1)
    expect(deletedAPI.put).not.toHaveBeenCalled()
  })
})
