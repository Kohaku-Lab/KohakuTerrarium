import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import { computed, defineComponent, h, nextTick, ref } from "vue"

vi.mock("@/platform/api/api", async (importOriginal) => ({
  ...(await importOriginal()),
  filesAPI: { findFiles: vi.fn(), at: vi.fn() },
}))

import { pointedFile } from "@/features/canvas/pointing/fileReference"
import { useEditorStore } from "@/features/editor/store/editor"
import RoomComposer from "@/features/room/composer/RoomComposer.vue"
import { mountInRoom } from "@/features/room/testing/roomHost"
import { useNamedFiles } from "@/features/session/chat/mention/useNamedFiles"
import ChatComposerBar from "@/features/session/chat/ChatComposerBar.vue"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { filesAPI } from "@/platform/api/api"

const wrote = (path) => ({
  role: "assistant",
  parts: [{ type: "tool", name: "write", status: "done", args: { path } }],
})
const creatures = [
  { name: "ann", creature_id: "ann_1", pwd: "/w", listen_channels: ["tasks"], send_channels: [] },
  { name: "bo", creature_id: "bo_1", pwd: "/x", home_node: "lab", listen_channels: ["tasks"] },
]
const no = { open: ref(false), entries: ref([]), selectedIndex: ref(0), reopen() {} }
const slash = { ...no, loading: ref(false), error: ref(null), activeDescendant: ref(null) }

let composer
let wrapper
function show(tab, Component) {
  const Host = defineComponent({
    setup() {
      const tabKey = computed(() => tab)
      composer = {
        slash,
        inputText: ref(""),
        attachments: ref([]),
        composerEl: ref(null),
        processing: ref(false),
        placeholder: ref(""),
        labels: ref({}),
        send: vi.fn(),
        onInputChanged: vi.fn(),
        onAttachmentsChanged: vi.fn(),
        named: useNamedFiles(useSessionV2(), tabKey),
      }
      const { chat } = useSessionV2()
      return () => h(Component, { composer, chat, tabKey: tab })
    },
  })
  // The store keeps its state in refs.
  const messagesByTab = ref({
    ann: [wrote("src/old.py"), wrote("src/cart.py")],
    bo: [wrote("far.py")],
    "ch:tasks": [],
  })
  const chat = { messagesByTab, queuedMessagesByTab: {}, activeTab: tab }
  const stubs = { ComposerModelPicker: true, ComposerContextMeter: true, ActionButtons: true }
  const host = mountInRoom(Host, { creatures, chat, stubs })
  wrapper = host.wrapper
  host.instance.value.pwd = "/w"
}

const box = () => wrapper.find("textarea")
async function type(text) {
  box().element.value = text
  box().element.setSelectionRange(text.length, text.length)
  await box().trigger("input")
  await nextTick()
}
const key = (name) => box().trigger("keydown", { key: name })
const listed = () => wrapper.findAll("[role=option]").map((el) => el.attributes("data-test"))
const settle = async () => {
  await vi.advanceTimersByTimeAsync(200)
  await flushPromises()
}
const pointed = () =>
  composer.attachments.value.map((one) => {
    const { path, machine, place } = pointedFile(one.existingPart)
    return [path, machine, place]
  })

beforeEach(() => {
  vi.useFakeTimers()
  setActivePinia(createPinia())
  localStorage.clear()
  filesAPI.findFiles.mockReset()
  const editor = useEditorStore()
  editor.openFiles = { "/w/b.py": { node: "_host" }, "/x/there.py": { node: "lab" } }
})
afterEach(() => {
  wrapper.unmount()
  vi.useRealTimers()
})

it("names a file to a creature: those in use at once, the others by a part of the name", async () => {
  show("ann", ChatComposerBar)
  await type("see @")
  expect(listed()).toEqual([
    "mention-file-src/cart.py",
    "mention-file-src/old.py",
    "mention-file-b.py",
  ])
  await settle()
  expect(filesAPI.findFiles).not.toHaveBeenCalled()

  filesAPI.findFiles.mockResolvedValue({
    children: [{ path: "/w/src/cart.py" }, { path: "/w/tests/test_cart.py" }],
  })
  await type("see @ca")
  await type("see @cart")
  expect(listed()).toEqual(["mention-file-src/cart.py"])
  await settle()
  expect(filesAPI.findFiles.mock.calls).toEqual([["/w", "cart"]])
  expect(listed()).toEqual(["mention-file-src/cart.py", "mention-file-tests/test_cart.py"])
  await key("ArrowDown")
  await key("Enter")
  await nextTick()
  expect(composer.inputText.value).toBe("see @test_cart.py ")
  expect(pointed()).toEqual([["tests/test_cart.py", "", null]])
  expect(composer.send).not.toHaveBeenCalled()
  expect(listed()).toEqual([])

  // A command takes the path as text; a search that fails leaves the files in use.
  filesAPI.findFiles.mockRejectedValue(new Error("too old"))
  await type("/review @old")
  await settle()
  await key("Tab")
  await nextTick()
  expect(composer.inputText.value).toBe("/review src/old.py ")
  expect(pointed()).toHaveLength(1)

  // An answer that comes after the list is gone does not open it again.
  filesAPI.findFiles.mockResolvedValue({ children: [{ path: "/w/zebra.py" }] })
  await type("@zeb")
  await type("zeb")
  await settle()
  expect(listed()).toEqual([])
})

it("lists members and files in a channel, and looks on the machine of a creature", async () => {
  show("ch:tasks", RoomComposer)
  await type("@")
  expect(listed().slice(0, 2)).toEqual(["room-name-ann", "room-name-bo"])
  await type("@b.")
  await key("Enter")
  await nextTick()
  // Everyone reads it, whatever folder they work in.
  expect(pointed()).toEqual([["/w/b.py", "", null]])
  wrapper.unmount()

  const findFiles = vi.fn(async () => ({ children: [{ path: "/x/farther.py" }] }))
  filesAPI.at.mockReturnValue({ findFiles })
  show("bo", ChatComposerBar)
  await type("@")
  expect(listed()).toEqual(["mention-file-far.py", "mention-file-there.py"])
  await type("@far")
  await settle()
  expect(filesAPI.at).toHaveBeenCalledWith("lab")
  expect(findFiles).toHaveBeenCalledWith("/x", "far")
  expect(listed()).toEqual(["mention-file-far.py", "mention-file-farther.py"])
})
