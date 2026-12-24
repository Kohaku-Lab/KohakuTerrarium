import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { defineComponent, h, nextTick, reactive, ref } from "vue"

vi.mock("@/platform/api/api", () => {
  const readFile = vi.fn()
  return {
    default: { get: vi.fn() },
    filesAPI: { readFile, getTree: vi.fn(async () => null), at: () => ({ readFile }) },
    terrariumAPI: {},
    agentAPI: {},
    sessionAPI: {},
    settingsAPI: { getUIPrefs: vi.fn(async () => ({})), updateUIPrefs: vi.fn(async () => ({})) },
  }
})

import { pointedFile } from "@/features/canvas/pointing/fileReference"
import { useFileLinks } from "@/features/chat/markdown/fileLinks"
import { provideConversationFiles } from "@/features/session/model/files/conversationFiles"
import { tellsOpenFile } from "@/features/session/model/files/reference/tellsOpenFile"
import { createSessionV2, provideSessionV2 } from "@/features/session/model/sessionContext"
import { useEditorStore } from "@/features/editor/store/editor"
import api, { filesAPI } from "@/platform/api/api"

import WorkspaceTab from "./WorkspaceTab.vue"

const CART = "/w/src/cart.py"
const files = {}

const MonacoEditor = defineComponent({
  name: "MonacoEditor",
  props: ["place", "content", "filePath"],
  emits: ["mark"],
  template: "<div><slot name='mark' /></div>",
})
const DiffView = defineComponent({
  name: "DiffView",
  emits: ["ask"],
  template: "<div />",
})
let openLink
const ChatColumn = defineComponent({
  setup() {
    provideConversationFiles(ctx, () => "alice")
    return () => h(Links)
  },
})
const Links = defineComponent({
  setup() {
    openLink = useFileLinks()
    return () => h("div")
  },
})

let ctx
let wrapper
beforeEach(async () => {
  setActivePinia(createPinia())
  localStorage.clear()
  tellsOpenFile.value = true
  files[CART] = "import os\n\ndef total(self):\n    return 0\n"
  files["/w/b.py"] = "b = 1\n"
  filesAPI.readFile.mockImplementation(async (path) => {
    if (!(path in files)) throw new Error("missing")
    return { path, content: files[path] }
  })
  api.get.mockImplementation(async (_, { params }) => {
    const path = params.path.startsWith("/") ? params.path : `/w/${params.path}`
    if (!(path in files)) throw new Error("missing")
    return { data: { path, content: files[path] } }
  })
  const Host = defineComponent({
    setup() {
      ctx = provideSessionV2(
        createSessionV2({
          instance: ref({ id: "g1", pwd: "/w", creatures: [{ name: "alice", pwd: "/w" }] }),
          instanceId: ref("g1"),
          chat: reactive({ activeTab: "alice", _rootSourceName: "" }),
        }),
      )
      ctx.setTab("workspace")
      return () => h(WorkspaceTab)
    },
  })
  wrapper = mount(Host, {
    global: { stubs: { MonacoEditor, DiffView, ChatColumn, FileColumn: true } },
  })
  await flushPromises()
})

const monaco = () => wrapper.getComponent(MonacoEditor)
const says = () => ctx.viewing.said("alice")

describe("the Workspace and its chat", () => {
  it("asks about marked lines, says what is open, and leads back to them", async () => {
    expect(says()).toEqual({})
    await openLink({ path: "src/cart.py", line: 3 })
    await flushPromises()
    expect(ctx.tab.value).toBe("workspace")
    expect(monaco().props("place")).toEqual({ from: 3, to: 3 })
    expect(says()).toEqual({ path: "src/cart.py" })

    const quote = () => ({ text: "def total(self):\n    return 0", cut: false })
    monaco().vm.$emit("mark", { from: 3, to: 4, quote })
    await nextTick()
    const lines = { path: "src/cart.py", lines: [3, 4], text: quote().text }
    expect(says()).toEqual(lines)
    await wrapper.get("[data-test=ask-about]").trigger("click")
    await wrapper.get("[data-test=ask-about]").trigger("click")
    const [added, ...more] = ctx.column.attachments.value
    expect(more).toEqual([])
    expect(added.name).toBe("cart.py:3-4")

    // "Fix this" is sent beside the draft; a channel has no such button.
    const sendBeside = vi.fn()
    ctx.column.actions.value = { focus: vi.fn(), sendBeside }
    await wrapper.get("[data-test=ask-fix]").trigger("click")
    await flushPromises()
    const [text, [sent]] = sendBeside.mock.calls[0]
    expect(text).toBe("Fix this.")
    expect(pointedFile(sent.existingPart)).toEqual(pointedFile(added.existingPart))
    expect(ctx.column.attachments.value).toEqual([added])

    // Lines of an edit: the new ones are found in the file, the old ones go as removed.
    const fileColumn = wrapper.getComponent({ name: "FileColumn" })
    fileColumn.vm.$emit("open-file", "src/cart.py")
    await flushPromises()
    expect(useEditorStore().openFilePaths).toEqual([CART])
    const edit = { path: "src/cart.py", old: "x = 1\n", new: "    return 0\n" }
    fileColumn.vm.$emit("open-diff", edit)
    await nextTick()
    const askDiff = async (side, text) => {
      const quote = () => ({ text, cut: false })
      wrapper.getComponent(DiffView).vm.$emit("ask", { side, from: 1, to: 1, quote })
      await flushPromises()
      return pointedFile(ctx.column.attachments.value.at(-1).existingPart).place
    }
    expect(await askDiff("new", "    return 0")).toEqual({ lines: [4, 4], text: "    return 0" })
    expect(await askDiff("old", "x = 1")).toEqual({ text: "-x = 1", diff: true, lines: null })
    ctx.column.attachments.value = [added]
    useEditorStore().selectFile(CART)
    await wrapper.get(`[title="${CART}"]`).trigger("click")

    ctx.chat.activeTab = "ch:team"
    await nextTick()
    expect(wrapper.find("[data-test=ask-fix]").exists()).toBe(false)
    ctx.chat.activeTab = "alice"

    // The file moved on: the label finds the lines, and shows the old ones once they are gone.
    const said = pointedFile(added.existingPart)
    const follow = () => openLink({ ...said, line: 3, endLine: 4 })
    const store = useEditorStore()
    files[CART] = `# head\n${files[CART]}`
    await follow()
    expect(monaco().props("place")).toEqual({ from: 4, to: 5 })
    files[CART] = "total = sum\n"
    await follow()
    expect(monaco().props("place")).toBeNull()
    expect(wrapper.get("[data-test=old-lines] pre").text()).toBe(said.place.text)
    await wrapper.get("[data-test=old-lines-close]").trigger("click")
    expect(wrapper.find("[data-test=old-lines]").exists()).toBe(false)

    // Left out until another file is open, or for good with the switch in Settings.
    ctx.viewing.leaveOut()
    expect(says()).toEqual({})
    await openLink({ path: "b.py" })
    expect(says()).toEqual({ path: "b.py" })
    store.markEdited("/w/b.py")
    await nextTick()
    expect(says()).toEqual({ path: "b.py", unsaved: true })
    tellsOpenFile.value = false
    expect(says()).toEqual({})
    tellsOpenFile.value = true

    // What the editor cannot show opens beside the chat.
    await openLink({ path: "gone.py" })
    expect(ctx.side.value.payload.path).toBe("gone.py")
    expect(ctx.tab.value).toBe("chat")
    wrapper.unmount()
    expect(says()).toEqual({})
  })

  it("opens a picture of the tree, and says of a file it cannot open why", async () => {
    URL.createObjectURL = () => "blob:map"
    URL.revokeObjectURL = () => {}
    const answer = api.get.getMockImplementation()
    api.get.mockImplementation(async (url, options) =>
      url === "/files/raw" && options.params.path === "/w/map.png"
        ? { data: new Blob(["x"], { type: "image/png" }) }
        : answer(url, options),
    )
    const click = async (path) => {
      wrapper.getComponent({ name: "FileColumn" }).vm.$emit("open-file", path)
      await flushPromises()
    }
    const column = () => wrapper.get("[data-test=v2-editor-column]")
    await click("/w/b.py")
    await click("/w/map.png")
    expect(column().get("img").attributes("src")).toBe("blob:map")
    expect(wrapper.findComponent(MonacoEditor).exists()).toBe(false)
    // The creature hears which one is looked at.
    expect(says()).toEqual({ path: "map.png" })
    await click("/w/b.py")
    expect(says()).toEqual({ path: "b.py" })
    expect(column().find("img").exists()).toBe(false)
    expect(monaco().props("filePath")).toBe("/w/b.py")
    await click("/w/gone.py")
    expect(column().find("[data-test=file-error]").exists()).toBe(true)
  })
})
