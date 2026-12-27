import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

const { dragState, hostsState, startFileDrag } = vi.hoisted(() => ({
  dragState: { supported: true },
  hostsState: { activeHost: null },
  startFileDrag: vi.fn(),
}))

vi.mock("@/platform/desktop/hostBridge", () => ({
  fileDragOutSupported: () => dragState.supported,
  startFileDrag,
}))
vi.mock("@/platform/hosts/hosts", () => ({ useHostsStore: () => hostsState }))

import { clearActions, registerAction } from "@/ext/kinds/actions/actions"
import { useEditorStore } from "@/features/editor/editor"

import FileTreeView from "./FileTreeView.vue"

// A program that reads as a picture where the sign in it is not shown.
const TURNS = "holiday\u202egpj.exe"

const TREE = {
  path: "/w",
  name: "w",
  type: "directory",
  children: [
    { path: "/w/src", name: "src", type: "directory", children: [], has_children: true },
    { path: `/w/${TURNS}`, name: TURNS, type: "file" },
  ],
}

function mountTree() {
  setActivePinia(createPinia())
  const editor = useEditorStore()
  editor.treeRoot = "/w"
  editor.treeData = TREE
  editor.refreshTree = vi.fn(async () => {})
  return mount(FileTreeView, { props: { root: "/w" } })
}

const rows = (wrapper) => wrapper.findAll("button")
const dragStart = (row, dataTransfer = null) => {
  const event = new Event("dragstart", { cancelable: true, bubbles: true })
  event.dataTransfer = dataTransfer
  row.element.dispatchEvent(event)
  return event
}

beforeEach(() => {
  startFileDrag.mockReset()
  dragState.supported = true
  hostsState.activeHost = null
})

describe("FileTreeView context menu", () => {
  afterEach(clearActions)

  it("anchors a keyboard context menu to the file row", async () => {
    registerAction({ key: "open", label: "Open", options: { targets: ["file"] } })
    const wrapper = mountTree()
    const [, file] = rows(wrapper)
    vi.spyOn(file.element, "getBoundingClientRect").mockReturnValue(new DOMRect(40, 60, 100, 24))
    await file.trigger("contextmenu", { clientX: 0, clientY: 0 })
    const menu = document.querySelector('[role="menu"]')
    expect(menu.style.left).toBe("64px")
    expect(menu.style.top).toBe("84px")
    wrapper.unmount()
  })
})

describe("FileTreeView drag out", () => {
  it("hands a dragged file to the shell instead of the browser's own drag", () => {
    const wrapper = mountTree()
    const [, file] = rows(wrapper)

    expect(file.attributes("draggable")).toBe("true")
    const event = dragStart(file)

    expect(event.defaultPrevented).toBe(true)
    expect(startFileDrag).toHaveBeenCalledWith([`/w/${TURNS}`])
    expect(file.text()).toContain("holiday[U+202E]gpj.exe")
    wrapper.unmount()
  })

  it("leaves folders alone", () => {
    const wrapper = mountTree()
    const [folder] = rows(wrapper)

    expect(folder.attributes("draggable")).toBe("false")
    expect(dragStart(folder).defaultPrevented).toBe(false)
    expect(startFileDrag).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  it("is dragged into a chat without a shell that can drag, or for another machine's files", () => {
    dragState.supported = false
    let wrapper = mountTree()
    const dragged = () => {
      const setData = vi.fn()
      expect(dragStart(rows(wrapper)[1], { setData }).defaultPrevented).toBe(false)
      return JSON.parse(setData.mock.calls[0][1])
    }
    const file = dragged()
    expect(file).toEqual({ path: expect.stringMatching(/./), machine: "_host" })
    wrapper.unmount()

    dragState.supported = true
    hostsState.activeHost = { id: "remote" }
    wrapper = mountTree()
    expect(dragged()).toEqual(file)
    expect(startFileDrag).not.toHaveBeenCalled()
    wrapper.unmount()
  })
})
