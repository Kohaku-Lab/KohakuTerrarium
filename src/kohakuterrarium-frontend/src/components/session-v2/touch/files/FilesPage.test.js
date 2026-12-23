import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { reactive } from "vue"

vi.mock("@/composables/useOpeningTap", () => ({ useOpeningTap: () => () => {} }))
vi.mock("@/utils/api", () => ({
  default: { get: vi.fn() },
  terrariumAPI: { getChanges: vi.fn(), getDiff: vi.fn() },
  filesAPI: { getTree: vi.fn() },
  sessionAPI: {},
  settingsAPI: { getUIPrefs: vi.fn(), updateUIPrefs: vi.fn() },
}))

import DiffPage from "./DiffPage.vue"
import FilesPage from "./FilesPage.vue"
import TurnFiles from "./TurnFiles.vue"
import { PHONE_INSTANCE, mountInSession, phoneChat } from "@/components/session-v2/phone/phoneHost"
import { filesAPI, terrariumAPI } from "@/utils/api"

const instance = {
  ...PHONE_INSTANCE,
  pwd: "/w",
  creatures: PHONE_INSTANCE.creatures.map((c) => ({ ...c, pwd: "/w", home_node: "_host" })),
}
const write = (path, content = "x") => ({
  type: "tool",
  name: "write",
  args: { path, content },
  status: "done",
})
const answer = (...parts) => ({ role: "assistant", parts })
const chatWith = (messagesByTab) => phoneChat({ messagesByTab })
const CHANGES = {
  root: "/w",
  base: { branch: "main" },
  reason: null,
  files: [
    { path: "a.py", status: "modified", added: 1, removed: 1 },
    { path: "z.py", status: "added", added: 1, removed: 0 },
  ],
  repos: [{ root: "/w" }, { root: "/w/libs/dep", branch: "dev" }],
}
const line = (kind, old, now, text) => ({ kind, old, new: now, text })
const hunk = (start, ...lines) => ({
  old_start: start,
  old_lines: 1,
  new_start: start,
  new_lines: lines.filter((l) => l.new != null).length,
  header: "",
  lines,
})
const DIFF = {
  root: "/w",
  status: "modified",
  added: 1,
  removed: 1,
  hunks: [
    hunk(
      9,
      line("context", 9, 9, "nine"),
      line("removed", 10, null, "ten"),
      line("added", null, 10, "TEN"),
    ),
  ],
}

const find = (wrapper, name) => wrapper.find(`[data-test='${name}']`)
const tap = (wrapper, name) => find(wrapper, name).trigger("click")
const rows = (wrapper) =>
  wrapper
    .findAll("[data-test^='file-']")
    .map((row) => row.attributes("data-test").replace("file-", ""))

beforeEach(() => {
  setActivePinia(createPinia())
  vi.clearAllMocks()
  terrariumAPI.getChanges.mockResolvedValue(CHANGES)
  terrariumAPI.getDiff.mockResolvedValue(DIFF)
})

describe("FilesPage", () => {
  it("asks once for a shared folder, puts written files first and filters by creature", async () => {
    const chat = chatWith({ root: [answer(write("z.py"))], worker: [answer(write("a.py"))] })
    const { wrapper, ctx } = mountInSession(FilesPage, { instance, chat })
    await flushPromises()
    expect(terrariumAPI.getChanges.mock.calls).toEqual([["g1", "worker", { root: "" }]])
    expect(find(wrapper, "files-view-changes").text()).toMatch(/ 2$/)
    expect(find(wrapper, "files-base").text()).toContain("main")
    expect(find(wrapper, "files-unread").exists()).toBe(false)

    await tap(wrapper, "files-who-lead")
    expect(rows(wrapper)).toEqual(["z.py"])
    await tap(wrapper, "file-z.py")
    expect(ctx.side.value).toMatchObject({
      kind: "diff",
      payload: { path: "/w/z.py", creature: "worker", root: "/w", at: 0, list: [{}] },
    })
  })

  it("loads again when a turn has ended, not when one starts", async () => {
    const chat = chatWith({ root: [], worker: [] })
    mountInSession(FilesPage, { instance, chat })
    await flushPromises()
    chat.processingByTab = { worker: true }
    await flushPromises()
    expect(terrariumAPI.getChanges).toHaveBeenCalledTimes(1)
    chat.processingByTab = { worker: false }
    await flushPromises()
    expect(terrariumAPI.getChanges).toHaveBeenCalledTimes(2)
  })

  it("says so without Git and still lists what was written", async () => {
    terrariumAPI.getChanges.mockResolvedValue({
      root: null,
      base: null,
      reason: "not_a_repository",
      files: [],
      repos: [],
    })
    const chat = chatWith({ root: [answer(write("a.py"))] })
    const { wrapper } = mountInSession(FilesPage, { instance, chat })
    await flushPromises()
    expect(find(wrapper, "files-reason").exists()).toBe(true)
    expect(find(wrapper, "files-unread").exists()).toBe(true)
    expect(rows(wrapper)).toEqual(["a.py"])
  })

  it("walks the folder without leaving it and puts a chosen path into the message", async () => {
    filesAPI.getTree.mockImplementation(async (path) => ({
      children:
        path === "/w"
          ? [
              { name: "b.txt", path: "/w/b.txt", type: "file" },
              { name: "src", path: "/w/src", type: "directory" },
            ]
          : [{ name: "my file.py", path: "/w/src/my file.py", type: "file" }],
    }))
    const { wrapper, ctx } = mountInSession(FilesPage, {
      instance,
      chat: chatWith({}),
      props: { payload: { pick: true } },
    })
    const insert = vi.fn()
    ctx.column.actions.value = { insert }
    await flushPromises()
    expect(terrariumAPI.getChanges).not.toHaveBeenCalled()
    expect(find(wrapper, "folder-up").attributes("disabled")).toBeDefined()
    await tap(wrapper, "entry-src")
    await flushPromises()
    expect(find(wrapper, "folder-here").text()).toBe("w/src")
    await tap(wrapper, "entry-my file.py")
    await flushPromises()
    expect(insert).toHaveBeenCalledWith("`src/my file.py` ")
  })
})

describe("DiffPage", () => {
  const list = ["/w/a.py", "/w/gone.py"].map((path) => ({ path, creature: "worker", root: "/w" }))
  const open = (at, chat) =>
    mountInSession(DiffPage, { instance, chat, props: { payload: { ...list[at], list, at } } })

  it("quotes the picked lines to the creature that wrote the file", async () => {
    const chat = chatWith({ root: [answer(write("a.py"))], worker: [] })
    chat.activeTab = "worker"
    const { wrapper, ctx } = open(0, chat)
    await flushPromises()
    expect(terrariumAPI.getDiff).toHaveBeenCalledWith("g1", "worker", {
      path: "a.py",
      oldPath: undefined,
      root: "/w",
      context: 3,
    })
    const insert = vi.fn()
    ctx.column.actions.value = { insert }
    await tap(wrapper, "diff-ask-0")
    expect(find(wrapper, "diff-place").text()).toBe("a.py:10")
    await tap(wrapper, "diff-line-up")
    expect(find(wrapper, "diff-place").text()).toBe("a.py:9")
    await tap(wrapper, "diff-ask")
    await flushPromises()
    expect(chat.activeTab).toBe("root")
    expect(insert).toHaveBeenCalledWith("a.py:9\n```diff\n nine\n```\n")
  })

  it("shows more of the file on request and keeps what is shown until then", async () => {
    const { wrapper } = open(0, chatWith({}))
    await flushPromises()
    let send
    terrariumAPI.getDiff.mockReturnValue(new Promise((done) => (send = done)))
    await tap(wrapper, "diff-gap-0")
    expect(terrariumAPI.getDiff.mock.calls[1][2].context).toBe(25)
    expect(wrapper.text()).toContain("TEN")
    send({ ...DIFF, hunks: [hunk(1, line("context", 1, 1, "one"), line("added", null, 2, "TEN"))] })
    await flushPromises()
    expect(find(wrapper, "diff-gap-0").exists()).toBe(false)
    expect(wrapper.text()).toContain("one")
  })

  it("tells from the calls what was written when Git has no difference", async () => {
    const chat = chatWith({ worker: [answer(write("gone.py", "first\nsecond"))] })
    const { wrapper } = open(1, chat)
    await flushPromises()
    expect(terrariumAPI.getDiff).not.toHaveBeenCalled()
    expect(find(wrapper, "diff-note-rebuilt").exists()).toBe(true)
    expect(find(wrapper, "unified-diff").text()).toContain("second")
  })

  it("does not show a late answer for the file before", async () => {
    let late
    terrariumAPI.getDiff.mockReturnValueOnce(new Promise((done) => (late = done)))
    const chat = chatWith({ worker: [answer(write("gone.py", "second file"))] })
    const props = reactive({ payload: { ...list[0], list, at: 0 } })
    const { wrapper } = mountInSession(DiffPage, { instance, chat, props })
    await flushPromises()
    props.payload = { ...list[1], list, at: 1 }
    await flushPromises()
    late(DIFF)
    await flushPromises()
    expect(find(wrapper, "touch-title").text()).toBe("gone.py")
    expect(wrapper.text()).toContain("second file")
    expect(wrapper.text()).not.toContain("TEN")
  })

  it("gives the reason when the changes cannot be read", async () => {
    terrariumAPI.getChanges.mockRejectedValue(new Error("offline"))
    const { wrapper } = open(0, chatWith({}))
    await flushPromises()
    expect(find(wrapper, "diff-body").find("[role=alert]").text()).toBe("offline")
    expect(find(wrapper, "diff-note-noDiff").exists()).toBe(false)
  })
})

describe("TurnFiles", () => {
  it("lists the turn's files, folds many and opens one with the others beside it", async () => {
    const messages = [answer(...["a", "b", "c", "d", "e"].map((n) => write(`src/${n}.py`)))]
    const { wrapper, ctx } = mountInSession(TurnFiles, {
      instance,
      chat: chatWith({ root: messages }),
      props: { messages, index: 0 },
    })
    const files = () => wrapper.findAll("[data-test^='turn-file-']").length
    expect(files()).toBe(3)
    await tap(wrapper, "turn-files-all")
    expect(files()).toBe(5)
    await tap(wrapper, "turn-file-1")
    expect(ctx.side.value.payload).toMatchObject({ path: "/w/src/d.py", creature: "lead", at: 1 })
    expect(ctx.side.value.payload.list).toHaveLength(5)
  })

  it("is not there for a turn that wrote nothing", () => {
    const messages = [answer({ type: "tool", name: "read", args: { path: "a" }, status: "done" })]
    const { wrapper } = mountInSession(TurnFiles, {
      instance,
      chat: chatWith({}),
      props: { messages, index: 0 },
    })
    expect(find(wrapper, "turn-files").exists()).toBe(false)
  })
})
