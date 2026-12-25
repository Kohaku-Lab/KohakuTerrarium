import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/features/studio/api/api", () => ({
  workspaceAPI: { get: vi.fn(), open: vi.fn() },
  starterAPI: { list: vi.fn(async () => []) },
  raiseAPI: { begin: vi.fn() },
}))
vi.mock("@/features/shell/newSession/NewSessionDialog.vue", () => ({
  default: { name: "NewSessionDialog", props: ["mode", "initialConfig"], template: "<i />" },
}))

import { raiseAPI, workspaceAPI } from "@/features/studio/api/api"
import { _resetStudioRouteForTests, useStudioRoute } from "@/features/studio/app/useStudioRoute"
import { takeForKeeper } from "@/features/studio/raise/begun"
import { sentence } from "@/features/studio/start/sentence"
import { useStudioWorkspaceStore } from "@/features/studio/store/workspace"
import StudioStart from "./StudioStart.vue"

const SUMMARY = {
  root: "/project",
  ref_prefix: "@",
  is_project: true,
  creatures: [
    { name: "Post", folder: "post", path: "/project/creatures/post", description: "Reads mail" },
  ],
  terrariums: [{ name: "morning", ref: "@/terrariums/morning", members: ["post", "calendar"] }],
  modules: {
    tools: [
      { name: "echo", source: "workspace", users: ["post"] },
      { name: "read", source: "builtin" },
    ],
    plugins: [
      { name: "otel", source: "workspace-manifest", editable: true, path: "p/otel.py", users: [] },
      { name: "foreign", source: "package:other", editable: false },
    ],
  },
}

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  raiseAPI.begin.mockReset()
  sentence.value = ""
  _resetStudioRouteForTests()
})

async function open(summary = SUMMARY) {
  const ws = useStudioWorkspaceStore()
  ws.summary = summary
  ws.root = summary.root
  const w = mount(StudioStart, { attachTo: document.body })
  await flushPromises()
  return w
}
const at = (w, name) => w.find(`[data-test='${name}']`)

describe("StudioStart", () => {
  it("makes a creature on Enter, once, for the keeper to build what the sentence says", async () => {
    let made
    raiseAPI.begin.mockReturnValue(new Promise((done) => (made = done)))
    const w = await open()
    const box = at(w, "studio-sentence-text")
    await box.trigger("keydown", { key: "Enter" })
    await box.setValue("  Read my mail ")
    await box.trigger("keydown", { key: "Enter", isComposing: true })
    await box.trigger("keydown", { key: "Enter", shiftKey: true })
    expect(raiseAPI.begin).not.toHaveBeenCalled()
    await box.trigger("keydown", { key: "Enter" })
    await box.trigger("keydown", { key: "Enter" })
    expect(raiseAPI.begin).toHaveBeenCalledTimes(1)
    made({ name: "new-creature" })
    await flushPromises()
    expect(useStudioRoute().route.value).toEqual({ view: "creature", name: "new-creature" })
    expect(takeForKeeper("new-creature")).toContain("Read my mail")
    expect(sentence.value).toBe("")
    w.unmount()
  })

  it.each([
    ["an installed package: into the user's project", { linked: false }, ["@"]],
    ["a folder of the user that is a package: there", { linked: true }, []],
  ])("raises a creature while there is open %s", async (_what, how, opened) => {
    const order = []
    workspaceAPI.open.mockImplementation(async (path) => (order.push(path), SUMMARY))
    raiseAPI.begin.mockImplementation(async () => (order.push("begin"), { name: "new-creature" }))
    const w = await open({ ...SUMMARY, root: "/pkg", package: { name: "garden", ...how } })
    expect(at(w, "studio-into-project").exists()).toBe(!how.linked)
    await at(w, "studio-sentence-text").setValue("Read my mail")
    await at(w, "studio-sentence-text").trigger("keydown", { key: "Enter" })
    await flushPromises()
    expect(order).toEqual([...opened, "begin"])
    w.unmount()
  })

  it("keeps the sentence when no creature could be made, and says why", async () => {
    raiseAPI.begin.mockRejectedValue(new Error("The disk is full"))
    const w = await open()
    await at(w, "studio-sentence-text").setValue("Read my mail")
    await at(w, "studio-sentence-text").trigger("keydown", { key: "Enter" })
    await flushPromises()
    expect(at(w, "studio-refusal").text()).toBe("The disk is full")
    w.unmount()
    const again = await open()
    expect(at(again, "studio-sentence-text").element.value).toBe("Read my mail")
    again.unmount()
  })

  it("lists creatures, teams and only the parts one may change, and opens each", async () => {
    const w = await open()
    const { route } = useStudioRoute()
    expect(at(w, "studio-module-tools-read").exists()).toBe(false)
    expect(at(w, "studio-module-plugins-foreign").exists()).toBe(false)
    await at(w, "studio-module-plugins-otel").trigger("click")
    expect(route.value).toEqual({ view: "module", kind: "plugins", name: "otel" })
    await at(w, "studio-creature-Post").trigger("click")
    expect(route.value).toEqual({ view: "creature", name: "post" })
    await at(w, "studio-terrarium-morning").trigger("click")
    expect(w.findComponent({ name: "NewSessionDialog" }).props()).toMatchObject({
      mode: "terrarium",
      initialConfig: "@/terrariums/morning",
    })
    w.unmount()
  })

  it("has nothing but the sentence and the parts to make in an empty folder", async () => {
    const w = await open({
      root: "/plain",
      ref_prefix: null,
      is_project: false,
      creatures: [],
      modules: {},
    })
    expect(at(w, "studio-contents").exists()).toBe(false)
    expect(at(w, "studio-sentence-text").exists()).toBe(true)
    w.unmount()
  })
})
