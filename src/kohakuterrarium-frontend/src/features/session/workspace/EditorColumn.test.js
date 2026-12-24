import { flushPromises, shallowMount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"
import { ref } from "vue"

const openSide = vi.hoisted(() => vi.fn())
vi.mock("@/features/session/model/sessionContext", () => ({
  useSessionV2: () => ({
    instanceId: ref("inst-1"),
    sessionId: ref("sid"),
    side: ref(null),
    chat: { _rootSourceName: "root", activeTab: "root" },
    instance: ref({
      pwd: "/work",
      home_node: "_host",
      creatures: [
        { name: "root", home_node: "_host" },
        { name: "bay", home_node: "desk" },
      ],
    }),
    openSide,
    viewing: { show() {} },
  }),
}))
vi.mock("@/features/session/model/v2Strings", () => ({ useV2T: () => (k) => k }))
vi.mock("@/features/session/model/files/reference/useAskAbout", () => ({
  useAskAbout: () => ({}),
}))
vi.mock("@/features/session/model/changes/useSettled", () => ({ useSettled() {} }))
vi.mock("@/features/session/model/changes/fileMarks", async () => {
  const { ref: made } = await import("vue")
  return { useFileMarks: () => ({ marks: made([]), refresh: async () => {} }) }
})

import EditorColumn from "./EditorColumn.vue"
import { useEditorStore } from "@/features/editor/store/editor"

beforeEach(() => {
  setActivePinia(createPinia())
  openSide.mockReset()
})

it.each([
  ["a picture", "shots/kiln.png", "_host", true, "root"],
  ["a picture of another machine", "kiln.png", "desk", true, "bay"],
  ["a text that cannot be read", "notes.md", "_host", false, "root"],
])("shows %s beside the chat", async (_what, path, node, reads, creature) => {
  const editor = useEditorStore()
  editor.node = node
  const read = vi.spyOn(editor, "openFile").mockResolvedValue(reads ? undefined : false)
  await shallowMount(EditorColumn).vm.openFile(path)
  await flushPromises()
  expect(openSide).toHaveBeenCalledWith("file", {
    path: `/work/${path}`,
    scope: { session: "sid", creature },
  })
  expect(read.mock.calls).toHaveLength(reads ? 0 : 1)
})

it("opens a text in the editor", async () => {
  const read = vi.spyOn(useEditorStore(), "openFile").mockResolvedValue(undefined)
  await shallowMount(EditorColumn).vm.openFile("src/cart.py")
  expect(read).toHaveBeenCalledWith("/work/src/cart.py")
  expect(openSide).not.toHaveBeenCalled()
})
