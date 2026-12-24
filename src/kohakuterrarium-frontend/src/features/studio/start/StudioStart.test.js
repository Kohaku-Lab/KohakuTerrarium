import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/features/studio/api/api", () => ({
  workspaceAPI: { get: vi.fn() },
  starterAPI: { list: vi.fn(async () => []) },
}))

import { _resetStudioRouteForTests, useStudioRoute } from "@/features/studio/app/useStudioRoute"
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
  sentence.value = ""
  _resetStudioRouteForTests()
})

async function open(summary = SUMMARY, props = {}) {
  const ws = useStudioWorkspaceStore()
  ws.summary = summary
  ws.root = summary.root
  const w = mount(StudioStart, { props, attachTo: document.body })
  await flushPromises()
  return w
}
const at = (w, name) => w.find(`[data-test='${name}']`)

describe("StudioStart", () => {
  it("begins a creature with the sentence on Enter, once, and keeps the sentence over other pages", async () => {
    const w = await open()
    const box = at(w, "studio-sentence-text")
    await box.trigger("keydown", { key: "Enter" })
    expect(w.emitted("begin")).toBeUndefined()
    await box.setValue("  Read my mail ")
    await box.trigger("keydown", { key: "Enter", isComposing: true })
    await box.trigger("keydown", { key: "Enter", shiftKey: true })
    expect(w.emitted("begin")).toBeUndefined()
    await box.trigger("keydown", { key: "Enter" })
    expect(w.emitted("begin")).toEqual([["Read my mail"]])
    await w.setProps({ busy: true })
    await box.trigger("keydown", { key: "Enter" })
    expect(w.emitted("begin")).toHaveLength(1)
    w.unmount()
    const again = await open()
    expect(at(again, "studio-sentence-text").element.value).toBe("  Read my mail ")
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
    expect(w.emitted("team")).toEqual([[SUMMARY.terrariums[0]]])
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
