import { flushPromises, mount } from "@vue/test-utils"
import { ElMessage, ElMessageBox } from "element-plus"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/platform/api/api", () => ({
  filesAPI: {
    at: vi.fn(),
    freeSpace: vi.fn(async () => 1e12),
    getTree: vi.fn(),
    readFile: vi.fn(async (path) => ({ content: `text of ${path}`, language: "" })),
    readBlob: vi.fn(async () => new Blob(["x"])),
    writeFile: vi.fn(),
    upload: vi.fn(),
    makeFolder: vi.fn(),
    rename: vi.fn(),
    remove: vi.fn(),
  },
}))

import FileTreeView from "@/features/session/workspace/FileTreeView.vue"
import { useEditorStore } from "@/features/editor/store/editor"
import { filesAPI } from "@/platform/api/api"

const FILE = { path: "/w/src/a.js", name: "a.js", type: "file" }
const TREES = {
  "/w": [
    { path: "/w/src", name: "src", type: "directory", children: [], has_children: true },
    { path: "/w/notes.md", name: "notes.md", type: "file" },
  ],
  "/w/src": [FILE],
}
const conflict = { response: { status: 409, data: { code: "exists", detail: "Already exists" } } }

let wrapper
let editor

async function tree(props = { editable: true }) {
  wrapper = mount(FileTreeView, { props: { root: "/w", ...props }, attachTo: document.body })
  editor = useEditorStore()
  await flushPromises()
}

const row = (name) => wrapper.findAll("button").find((button) => button.text() === name)
const menu = () => [...document.querySelectorAll('[role="menuitem"]')]
const words = () => menu().map((item) => item.textContent.trim())

async function pick(label) {
  menu()
    .find((item) => item.textContent.trim() === label)
    .click()
  await flushPromises()
}

async function openMenu(name) {
  if (name) await row(name).trigger("contextmenu", { clientX: 5, clientY: 5 })
  else await wrapper.trigger("contextmenu", { clientX: 5, clientY: 5 })
}

async function choose(...files) {
  const input = wrapper.find("[data-test='v2-file-picker']")
  Object.defineProperty(input.element, "files", { value: files, configurable: true })
  await input.trigger("change")
  await flushPromises()
}

beforeEach(() => {
  setActivePinia(createPinia())
  for (const call of Object.values(filesAPI)) call.mockClear()
  filesAPI.getTree.mockImplementation(async (path) => ({
    path,
    type: "directory",
    children: structuredClone(TREES[path] || []),
  }))
  vi.spyOn(ElMessage, "error").mockImplementation(() => {})
  vi.spyOn(ElMessage, "warning").mockImplementation(() => {})
  vi.spyOn(HTMLInputElement.prototype, "click").mockImplementation(() => {})
})
afterEach(() => {
  wrapper.unmount()
  document.body.innerHTML = ""
  vi.restoreAllMocks()
})

describe("what can be done with the files of a tree", () => {
  it("offers a folder, a file and the top what fits each", async () => {
    await tree()
    await openMenu("src")
    expect(words()).toEqual(["New file", "New folder", "Upload files", "Rename", "Delete"])
    await pick("Rename")
    ElMessageBox.close()
    await openMenu("notes.md")
    expect(words()).toEqual(["Download", "Rename", "Delete"])
    document.querySelector(".graph-menu").parentElement.dispatchEvent(new Event("pointerdown"))
    await flushPromises()
    await openMenu()
    expect(words()).toEqual(["New file", "New folder", "Upload files"])
  })

  it("offers nothing where files cannot be changed", async () => {
    await tree({ editable: false })
    await openMenu("src")
    await openMenu()
    expect(menu()).toEqual([])
  })

  it("makes a file in a closed folder, opens the folder and the file", async () => {
    vi.spyOn(ElMessageBox, "prompt").mockResolvedValue({ value: " a.js " })
    await tree()
    await openMenu("src")
    await pick("New file")
    expect(filesAPI.upload).toHaveBeenCalledWith("/w/src/a.js", "")
    expect(row("a.js")).toBeTruthy()
    expect(editor.activeFilePath).toBe("/w/src/a.js")
    const { inputValidator } = ElMessageBox.prompt.mock.calls[0][2]
    expect(inputValidator("b.js")).toBe(true)
    expect(inputValidator("../b.js")).toMatch(/slash/)
  })

  it("does nothing when the name is not given", async () => {
    vi.spyOn(ElMessageBox, "prompt").mockRejectedValue("cancel")
    await tree()
    await openMenu()
    await pick("New folder")
    expect(filesAPI.makeFolder).not.toHaveBeenCalled()
  })

  it("uploads files one by one and asks before one replaces another", async () => {
    vi.spyOn(ElMessageBox, "confirm").mockResolvedValueOnce().mockRejectedValueOnce("cancel")
    const [one, two, three] = ["1.txt", "2.txt", "3.txt"].map((name) => new File(["x"], name))
    filesAPI.upload
      .mockRejectedValueOnce(conflict)
      .mockResolvedValueOnce({})
      .mockRejectedValueOnce(conflict)
      .mockResolvedValueOnce({})
    await tree()
    await openMenu()
    await pick("Upload files")
    await choose(one, two, three)
    expect(filesAPI.upload.mock.calls).toEqual([
      ["/w/1.txt", one],
      ["/w/1.txt", one, { replace: true }],
      ["/w/2.txt", two],
      ["/w/3.txt", three],
    ])
    expect(ElMessage.error).not.toHaveBeenCalled()
  })

  it("says when the disk is too small, and uploads all the same", async () => {
    filesAPI.freeSpace.mockResolvedValueOnce(2048)
    const big = new File([new Uint8Array(3000)], "big")
    await tree()
    await openMenu("src")
    await pick("Upload files")
    await choose(big)
    expect(filesAPI.freeSpace).toHaveBeenCalledWith("/w/src")
    expect(ElMessage.warning.mock.calls[0][0].message).toMatch(/2\.9 KB.*only 2\.0 KB/)
    expect(filesAPI.upload).toHaveBeenCalledWith("/w/src/big", big)
  })

  it("does not take every conflict for a file that exists", async () => {
    vi.spyOn(ElMessageBox, "confirm")
    const data = { code: "remote", detail: "Update KohakuTerrarium on worker" }
    filesAPI.upload.mockRejectedValueOnce({ response: { status: 409, data } })
    await tree()
    await openMenu()
    await pick("Upload files")
    await choose(new File(["x"], "1.txt"))
    expect(ElMessageBox.confirm).not.toHaveBeenCalled()
    expect(ElMessage.error).toHaveBeenCalledWith(expect.stringContaining("on worker"))
  })

  it("works on the machine of the session, and leaves this server's files alone", async () => {
    const calls = Object.keys(filesAPI).filter((name) => name !== "at")
    const worker = Object.fromEntries(
      calls.map((name) => [name, vi.fn(filesAPI[name].getMockImplementation())]),
    )
    filesAPI.at.mockImplementation(() => worker)
    vi.spyOn(ElMessageBox, "prompt").mockResolvedValue({ value: "b.md" })
    await tree({ editable: true, node: "gpu-box" })
    await editor.openFile("/w/notes.md")
    editor.updateContent("/w/notes.md", "typed")
    await editor.saveFile("/w/notes.md")
    for (const call of calls) filesAPI[call].mockClear()
    await openMenu("notes.md")
    await pick("Rename")
    expect(new Set(filesAPI.at.mock.calls.flat())).toEqual(new Set(["gpu-box"]))
    expect(worker.writeFile).toHaveBeenCalledWith("/w/notes.md", "typed")
    expect(worker.rename).toHaveBeenCalledWith("/w/notes.md", "/w/b.md")
    expect(editor.openFiles["/w/b.md"].node).toBe("gpu-box")
    expect(filesAPI.rename).not.toHaveBeenCalled()
  })

  it("says why an upload failed and shows what arrived before", async () => {
    filesAPI.upload.mockResolvedValueOnce({}).mockRejectedValueOnce({
      response: { status: 403, data: { detail: { message: "This folder is not open" } } },
    })
    await tree()
    const before = filesAPI.getTree.mock.calls.length
    await openMenu()
    await pick("Upload files")
    await choose(new File(["x"], "1.txt"), new File(["x"], "2.txt"))
    expect(ElMessage.error).toHaveBeenCalledWith("That did not work: This folder is not open")
    expect(filesAPI.getTree.mock.calls.length).toBeGreaterThan(before)
    expect(wrapper.find('[role="status"]').exists()).toBe(false)
  })

  it("renames a folder and keeps its files open at their new place", async () => {
    vi.spyOn(ElMessageBox, "prompt").mockResolvedValue({ value: "lib" })
    await tree()
    await editor.openFile("/w/src/a.js")
    await editor.openFile("/w/notes.md")
    await openMenu("src")
    await pick("Rename")
    expect(filesAPI.rename).toHaveBeenCalledWith("/w/src", "/w/lib")
    expect([...editor.openFilePaths].sort()).toEqual(["/w/lib/a.js", "/w/notes.md"])
    expect(editor.activeFilePath).toBe("/w/notes.md")
  })

  it("does not rename what holds unsaved text", async () => {
    vi.spyOn(ElMessageBox, "prompt")
    await tree()
    await editor.openFile("/w/src/a.js")
    editor.updateContent("/w/src/a.js", "typed")
    await openMenu("src")
    await pick("Rename")
    expect(ElMessage.warning).toHaveBeenCalled()
    expect(ElMessageBox.prompt).not.toHaveBeenCalled()
    expect(filesAPI.rename).not.toHaveBeenCalled()
  })

  it("deletes only after a yes, and closes what was open", async () => {
    vi.spyOn(ElMessageBox, "confirm").mockRejectedValueOnce("cancel").mockResolvedValueOnce()
    await tree()
    await editor.openFile("/w/src/a.js")
    await openMenu("src")
    await pick("Delete")
    expect(filesAPI.remove).not.toHaveBeenCalled()
    await openMenu("src")
    await pick("Delete")
    expect(ElMessageBox.confirm.mock.calls[1][0]).toContain("everything in it")
    expect(filesAPI.remove).toHaveBeenCalledWith("/w/src")
    expect(editor.openFilePaths).toEqual([])
  })
})
