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
import { tellsOpenFile } from "@/features/session/model/files/reference/viewing"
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
  filesAPI.readFile.mockImplementation(async (path) => ({ path, content: files[path] }))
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
  wrapper = mount(Host, { global: { stubs: { MonacoEditor, ChatColumn, FileColumn: true } } })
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
})
