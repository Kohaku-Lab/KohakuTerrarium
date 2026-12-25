import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { filesAPI } from "@/platform/api/api"
import { unsavedKinds } from "@/platform/pageVersion/unsavedWork"

import { useEditorStore } from "./editor"

vi.mock("@/platform/api/api", () => ({
  filesAPI: { writeFile: vi.fn(), readFile: vi.fn(), getTree: vi.fn() },
}))
vi.mock("@/platform/scope/useScope", () => ({
  injectScope: () => null,
  registerScopeDisposer: () => {},
}))

let editor
let disk

beforeEach(async () => {
  localStorage.clear()
  setActivePinia(createPinia())
  vi.clearAllMocks()
  vi.spyOn(console, "error").mockImplementation(() => {})
  disk = { "a.txt": "one" }
  filesAPI.readFile.mockImplementation(async (path) => ({ content: disk[path], language: "" }))
  filesAPI.writeFile.mockImplementation(async (path, content) => {
    disk[path] = content
  })
  editor = useEditorStore("sync-test")
  await editor.openFile("a.txt")
})
afterEach(() => vi.restoreAllMocks())

describe("editor disk sync", () => {
  it("reloads a clean buffer the agent changed on disk", async () => {
    disk["a.txt"] = "two"
    await editor.syncFromDisk("a.txt")
    expect(editor.openFiles["a.txt"]).toMatchObject({
      content: "two",
      dirty: false,
      conflict: false,
    })
  })

  it("keeps a dirty buffer and flags a conflict only when the disk changed", async () => {
    editor.updateContent("a.txt", "mine")
    await editor.syncFromDisk("a.txt")
    expect(editor.openFiles["a.txt"]).toMatchObject({ content: "mine", conflict: false })
    disk["a.txt"] = "agent"
    await editor.syncFromDisk("a.txt")
    expect(editor.openFiles["a.txt"]).toMatchObject({
      content: "mine",
      dirty: true,
      conflict: true,
    })
    await editor.saveFile("a.txt")
    expect(disk["a.txt"]).toBe("mine")
    expect(editor.openFiles["a.txt"]).toMatchObject({
      dirty: false,
      conflict: false,
      saveError: "",
    })
    await editor.syncFromDisk("a.txt")
    expect(editor.openFiles["a.txt"].conflict).toBe(false)
  })

  it("does not write over a change nobody has seen; the next save does", async () => {
    editor.updateContent("a.txt", "mine")
    disk["a.txt"] = "agent"
    await editor.saveFile("a.txt")
    expect(disk["a.txt"]).toBe("agent")
    expect(editor.openFiles["a.txt"]).toMatchObject({
      content: "mine",
      dirty: true,
      conflict: true,
    })
    await editor.saveFile("a.txt")
    expect(disk["a.txt"]).toBe("mine")
    expect(editor.openFiles["a.txt"]).toMatchObject({ dirty: false, conflict: false })
  })

  it("records a failed save on the buffer and clears it on the next success", async () => {
    editor.updateContent("a.txt", "x")
    filesAPI.writeFile.mockRejectedValueOnce({ response: { data: { detail: "read-only" } } })
    await editor.saveFile("a.txt")
    expect(editor.openFiles["a.txt"]).toMatchObject({ dirty: true, saveError: "read-only" })
    await editor.saveFile("a.txt")
    expect(editor.openFiles["a.txt"]).toMatchObject({ dirty: false, saveError: "" })
  })

  it("reverting a conflicted buffer takes the disk version", async () => {
    editor.updateContent("a.txt", "mine")
    disk["a.txt"] = "agent"
    await editor.syncFromDisk("a.txt")
    await editor.revertFile("a.txt")
    expect(editor.openFiles["a.txt"]).toMatchObject({
      content: "agent",
      dirty: false,
      conflict: false,
    })
  })
})

describe("unsaved files over a reload of the page", () => {
  const reload = () => {
    setActivePinia(createPinia())
    editor = useEditorStore("sync-test")
  }

  it("opens them again as they were typed, the last one in front, and says when the disk changed", async () => {
    disk["b.txt"] = "b"
    disk["clean.txt"] = "clean"
    await editor.openFile("b.txt")
    editor.openFiles["b.txt"].node = "worker"
    await editor.openFile("clean.txt")
    editor.updateContent("b.txt", "my b")
    editor.updateContent("a.txt", "mine")
    expect(unsavedKinds()).toEqual([])

    reload()
    expect(editor.openFilePaths).toEqual(["b.txt", "a.txt"])
    expect(editor.activeFile).toMatchObject({ content: "mine", dirty: true })
    expect(editor.openFiles["b.txt"]).toMatchObject({ content: "my b", node: "worker" })
    await editor.syncFromDisk("a.txt")
    expect(editor.activeFile.conflict).toBe(false)
    disk["a.txt"] = "agent"
    await editor.syncFromDisk("a.txt")
    expect(editor.activeFile).toMatchObject({ content: "mine", conflict: true })
  })

  it("forgets a file that was saved, reverted or closed", async () => {
    for (const path of ["b.txt", "c.txt"]) {
      disk[path] = path
      await editor.openFile(path)
    }
    for (const path of ["a.txt", "b.txt", "c.txt"]) editor.updateContent(path, "mine")
    await editor.saveFile("a.txt")
    await editor.revertFile("b.txt")
    editor.closeFile("c.txt")
    reload()
    expect(editor.openFilePaths).toEqual([])
  })

  it("opens a file as it was after a change in it was taken back", async () => {
    disk["a.txt"] = "one\ntheirs"
    await editor.revertFile("a.txt")
    editor.updateContent("a.txt", "mine\ntheirs")
    disk["a.txt"] = "one"
    const { revision } = editor.activeFile
    await editor.afterUndo("a.txt", { text: "mine", revision })
    expect(unsavedKinds()).toEqual([])
    reload()
    await editor.syncFromDisk("a.txt")
    expect(editor.activeFile).toMatchObject({ content: "mine", dirty: true, conflict: false })
  })

  it("takes a file as saved when the page went away before the save was confirmed", async () => {
    editor.updateContent("a.txt", "mine")
    disk["a.txt"] = "mine"
    reload()
    await editor.syncFromDisk("a.txt")
    expect(editor.activeFile).toMatchObject({ dirty: false, conflict: false })
    reload()
    expect(editor.openFilePaths).toEqual([])
  })

  it("keeps what another window of the same session writes", () => {
    editor.updateContent("a.txt", "mine")
    const mine = editor
    reload()
    editor.closeFile("a.txt")
    editor.openFiles["b.txt"] = { content: "b", dirty: false }
    editor.updateContent("b.txt", "theirs")
    mine.updateContent("a.txt", "mine again")
    reload()
    expect(editor.openFilePaths).toEqual(["b.txt", "a.txt"])
  })

  it("counts a file as unsaved work while this device has not taken it", () => {
    editor.updateContent("a.txt", "mine")
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new DOMException("full", "QuotaExceededError")
    })
    editor.updateContent("a.txt", "mine, longer")
    expect(editor.activeFile.content).toBe("mine, longer")
    expect(unsavedKinds()).toEqual(["files"])
  })
})

describe("editor tree errors", () => {
  it("exposes a failed tree load and clears it on success", async () => {
    filesAPI.getTree.mockRejectedValueOnce(new Error("forbidden"))
    editor.setTreeRoot("/r")
    await vi.waitFor(() => expect(editor.treeError).toBe("forbidden"))
    expect(editor.treeData).toBe(null)
    filesAPI.getTree.mockResolvedValueOnce({ path: "/r", children: [] })
    await editor.refreshTree()
    expect(editor.treeError).toBe("")
    expect(editor.treeData).toEqual({ path: "/r", children: [] })
  })
})
