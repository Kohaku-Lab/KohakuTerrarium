import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import { defineComponent, h, reactive, ref } from "vue"

const disks = vi.hoisted(() => ({
  _host: { "/w/notes.md": "home\n", "/srv/notes.md": "another file\n" },
  quarry: { "/srv/notes.md": "depths\n" },
}))
vi.mock("@/platform/api/api", () => {
  const on = (node) => ({
    readFile: async (path) => ({ path, content: disks[node][path] }),
    getTree: async (path) => ({
      name: path.split("/").at(-1),
      path,
      type: "directory",
      children: Object.keys(disks[node])
        .filter((file) => file.startsWith(`${path}/`))
        .map((file) => ({ name: file.slice(path.length + 1), path: file, type: "file" })),
    }),
  })
  return {
    default: { get: vi.fn() },
    filesAPI: { ...on("_host"), at: on },
    terrariumAPI: { getUndone: async () => [], getChanges: async () => ({ files: [] }) },
    agentAPI: {},
    sessionAPI: {},
    settingsAPI: { getUIPrefs: async () => ({}), updateUIPrefs: async () => ({}) },
  }
})

import { useEditorStore } from "@/features/editor/editor"
import { createSessionV2, provideSessionV2 } from "@/features/session/model/sessionContext"

import WorkspaceTab from "./WorkspaceTab.vue"

const read = { type: "tool", id: "r", name: "read", args: { path: "notes.md" }, status: "done" }
const TEAM = [
  { name: "alice", pwd: "/w", home_node: "_host" },
  { name: "bob", pwd: "/srv", home_node: "quarry" },
]

let wrapper
beforeEach(async () => {
  setActivePinia(createPinia())
  localStorage.clear()
  const Host = defineComponent({
    setup() {
      const ctx = provideSessionV2(
        createSessionV2({
          instance: ref({ id: "g1", pwd: "/w", home_node: "_host", creatures: TEAM }),
          instanceId: ref("g1"),
          chat: reactive({
            activeTab: "alice",
            _rootSourceName: "",
            messagesByTab: { bob: [{ id: "a", role: "assistant", parts: [read] }] },
          }),
        }),
      )
      ctx.setTab("workspace")
      return () => h(WorkspaceTab)
    },
  })
  wrapper = mount(Host, {
    attachTo: document.body,
    global: { stubs: { MonacoEditor: true, VditorEditor: true, ChatColumn: true } },
  })
  await flushPromises()
})
afterEach(() => wrapper.unmount())

const shown = () => {
  const editor = useEditorStore()
  return editor.activeFile && [editor.activeFile.node, editor.activeFile.content]
}
const press = async (role, name) => {
  const found = [...document.querySelectorAll(`[role=${role}]`)]
  found.find((one) => one.textContent.includes(name)).click()
  await flushPromises()
}

it("opens a file on the machine of the creature it belongs to, whatever the tree shows", async () => {
  // The one bob touched, though alice's folder is shown and this computer has a file there too.
  await wrapper.get("[data-test='v2-touched-toggle']").trigger("click")
  await wrapper.get("[title='/srv/notes.md']").trigger("click")
  await flushPromises()
  expect(shown()).toEqual(["quarry", "depths\n"])

  // The same path on this computer, by way of the tree.
  const editor = useEditorStore()
  await editor.openFile("/srv/notes.md", "_host")
  expect(shown()).toEqual(["_host", "another file\n"])

  await wrapper.get("[data-test='v2-file-folders']").trigger("click")
  await press("menuitem", "srv")
  await press("treeitem", "notes.md")
  expect(shown()).toEqual(["quarry", "depths\n"])
})
