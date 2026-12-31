import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { h, reactive } from "vue"

vi.mock("@/platform/navigation/useOpeningTap", () => ({ useOpeningTap: () => () => {} }))
vi.mock("@/platform/api/api", () => ({
  default: { get: vi.fn() },
  terrariumAPI: { getChanges: vi.fn(), getDiff: vi.fn() },
  filesAPI: { getTree: vi.fn(), at: vi.fn() },
  sessionAPI: {},
  settingsAPI: { getUIPrefs: vi.fn(), updateUIPrefs: vi.fn() },
}))

import DiffPage from "./DiffPage.vue"
import FilePage from "./FilePage.vue"
import FilesPage from "./FilesPage.vue"
import { PHONE_INSTANCE, mountInSession, phoneChat } from "@/features/session/testing/phoneHost"
import TurnChanges from "@/features/chat/changes/TurnChanges.vue"
import { provideChanges } from "@/features/session/model/changes/provideChanges"
import { pointedFile } from "@/features/files/reference/fileReference"
import { ElMessageBox } from "element-plus"
import api, { filesAPI, terrariumAPI } from "@/platform/api/api"

// A program that reads as a picture where the sign in it is not shown.
const TURNS = "holiday\u202egpj.exe"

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
/** As the conversation shows it, which knows what is taken back. */
const InTheChat = {
  inheritAttrs: false,
  setup(_, { attrs }) {
    provideChanges(() => attrs.creature)
    return () => h(TurnChanges, attrs)
  },
}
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

  it("walks the folder without leaving it and points at a chosen file in the message", async () => {
    filesAPI.getTree.mockImplementation(async (path) => ({
      children:
        path === "/w"
          ? [
              { name: "b.txt", path: "/w/b.txt", type: "file" },
              { name: "src", path: "/w/src", type: "directory" },
            ]
          : [{ name: TURNS, path: `/w/src/${TURNS}`, type: "file" }],
    }))
    const { wrapper, ctx } = mountInSession(FilesPage, {
      instance,
      chat: chatWith({}),
      props: { payload: { pick: true } },
    })
    await flushPromises()
    expect(terrariumAPI.getChanges).not.toHaveBeenCalled()
    expect(find(wrapper, "folder-up").attributes("disabled")).toBeDefined()
    await tap(wrapper, "entry-src")
    await flushPromises()
    expect(find(wrapper, "folder-here").text()).toBe("w/src")
    const row = find(wrapper, `entry-${TURNS}`)
    expect(row.text()).toContain("holiday[U+202E]gpj.exe")
    await row.trigger("click")
    await flushPromises()
    const [label] = ctx.column.attachments.value
    expect(pointedFile(label.existingPart).path).toBe(`src/${TURNS}`)
    expect(ctx.tab.value).toBe("chat")
    expect(wrapper.findAll("[data-test^='more-'], [data-test='folder-add']")).toEqual([])
  })

  it("adds, renames, downloads and deletes on the machine that holds the folder", async () => {
    const disk = new Map([
      ["/data/old.txt", "file"],
      ["/data/sub", "directory"],
    ])
    const saved = []
    const worker = {
      getTree: vi.fn(async (path) => ({
        path,
        children: [...disk]
          .filter(([p]) => p.slice(0, p.lastIndexOf("/")) === path)
          .map(([p, type]) => ({ path: p, name: p.split("/").pop(), type })),
      })),
      upload: vi.fn(async (path) => void disk.set(path, "file")),
      makeFolder: vi.fn(async (path) => void disk.set(path, "directory")),
      rename: vi.fn(async (from, to) => void (disk.delete(from), disk.set(to, "file"))),
      remove: vi.fn(async (path) => void disk.delete(path)),
      readBlob: vi.fn(async () => new Blob(["x"])),
      freeSpace: vi.fn(async () => 1e12),
    }
    filesAPI.at.mockReturnValue(worker)
    filesAPI.getTree.mockResolvedValue({ children: [] })
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function () {
      saved.push(this.download)
    })
    URL.createObjectURL = vi.fn(() => "blob:x")
    URL.revokeObjectURL = vi.fn()
    const [first, ...rest] = instance.creatures
    const { wrapper } = mountInSession(FilesPage, {
      instance: {
        ...instance,
        creatures: [{ ...first, pwd: "/data", home_node: "gpu-box" }, ...rest],
      },
      chat: chatWith({}),
    })
    await tap(wrapper, "files-view-all")
    expect(find(wrapper, "folder-add").exists()).toBe(false)
    expect(find(wrapper, "more-gpu-box: /data").exists()).toBe(false)
    await tap(wrapper, "entry-gpu-box: /data")
    await flushPromises()
    expect(filesAPI.at).toHaveBeenCalledWith("gpu-box")

    const sheet = () =>
      wrapper
        .findAll("[data-test^='folder-do-']")
        .map((row) => row.attributes("data-test").replace("folder-do-", ""))
    const run = async (from, id) => {
      await tap(wrapper, from)
      await tap(wrapper, `folder-do-${id}`)
      await flushPromises()
      expect(sheet()).toEqual([])
    }
    const entries = () =>
      wrapper.findAll("[data-test^='entry-']").map((row) => row.attributes("data-test").slice(6))
    const prompt = vi.spyOn(ElMessageBox, "prompt")
    const confirm = vi.spyOn(ElMessageBox, "confirm")

    await tap(wrapper, "folder-add")
    expect(sheet()).toEqual(["newFile", "newFolder", "upload"])
    prompt.mockResolvedValueOnce({ value: "made" })
    await run("folder-add", "newFolder")
    prompt.mockResolvedValueOnce({ value: "empty.md" })
    await run("folder-add", "newFile")
    expect(entries()).toEqual(["made", "sub", "empty.md", "old.txt"])
    expect(worker.upload).toHaveBeenCalledWith("/data/empty.md", "")

    vi.spyOn(HTMLInputElement.prototype, "click").mockImplementationOnce(() => {})
    await run("folder-add", "upload")
    const photo = new File(["x"], "photo.jpg")
    const input = find(wrapper, "folder-picker")
    Object.defineProperty(input.element, "files", { value: [photo] })
    await input.trigger("change")
    await flushPromises()
    expect(worker.upload).toHaveBeenLastCalledWith("/data/photo.jpg", photo)

    await tap(wrapper, "more-sub")
    expect(sheet()).toEqual(["rename", "delete"])
    prompt.mockResolvedValueOnce({ value: "new.txt" })
    await run("more-old.txt", "rename")
    await run("more-new.txt", "download")
    expect(worker.readBlob).toHaveBeenCalledWith("/data/new.txt")
    expect(saved).toEqual(["new.txt"])
    confirm.mockRejectedValueOnce("cancel")
    await run("more-new.txt", "delete")
    expect(entries()).toContain("new.txt")
    confirm.mockResolvedValueOnce()
    await run("more-new.txt", "delete")
    expect(entries()).toEqual(["made", "sub", "empty.md", "photo.jpg"])
    expect(terrariumAPI.getChanges.mock.calls.length).toBeGreaterThan(3)
    vi.restoreAllMocks()
  })
})

describe("DiffPage", () => {
  const list = ["/w/a.py", "/w/gone.py"].map((path) => ({ path, creature: "worker", root: "/w" }))
  const open = (at, chat) =>
    mountInSession(DiffPage, { instance, chat, props: { payload: { ...list[at], list, at } } })

  it("points the picked lines out to the creature that wrote the file", async () => {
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
    const focus = vi.fn()
    ctx.column.actions.value = { focus }
    await tap(wrapper, "diff-ask-0")
    expect(find(wrapper, "diff-place").text()).toBe("a.py:10")
    await tap(wrapper, "diff-line-up")
    expect(find(wrapper, "diff-place").text()).toBe("a.py:9")
    await tap(wrapper, "diff-ask")
    await flushPromises()
    expect(chat.activeTab).toBe("root")
    expect(focus).toHaveBeenCalledOnce()
    const [asked] = ctx.column.attachments.value
    expect(asked.name).toBe("a.py:9")
    expect(pointedFile(asked.existingPart)).toEqual({
      path: "a.py",
      machine: "",
      place: { lines: [9, 9], text: " nine", diff: true },
    })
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

  it("shows what the chat has of a file while its machine is away", async () => {
    terrariumAPI.getChanges.mockRejectedValue(new Error("machine 'desk' is not connected"))
    const chat = chatWith({ worker: [answer(write("gone.py", "first\nsecond"))] })
    chat.machineAwayAt = () => "desk"
    const known = open(1, chat).wrapper
    await flushPromises()
    expect(find(known, "diff-body").find("[role=alert]").exists()).toBe(false)
    expect(find(known, "unified-diff").text()).toContain("second")

    const { wrapper } = open(0, chat)
    await flushPromises()
    expect(find(wrapper, "diff-body").find("[role=alert]").text()).toBe("desk is away.")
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

describe("the changes of a turn", () => {
  it("lists its files, few at first, and opens one with the others beside it", async () => {
    const show = vi.fn()
    const messages = [
      answer(...["a.py", "b.py", "c.py", TURNS, "e.py"].map((n) => write(`src/${n}`))),
    ]
    const { wrapper } = mountInSession(InTheChat, {
      instance,
      chat: chatWith({ root: messages }),
      props: { messages, index: 0, creature: "lead", show },
    })
    const files = () => wrapper.findAll("[data-test^='turn-file-']").length
    expect(files()).toBe(0)
    await tap(wrapper, "turn-changes-toggle")
    expect(files()).toBe(3)
    await tap(wrapper, "turn-changes-all")
    expect(files()).toBe(5)
    const row = find(wrapper, "turn-file-1")
    expect(row.text()).toContain("holiday[U+202E]gpj.exe")
    await row.trigger("click")
    const [list, at] = show.mock.lastCall
    expect(list[at]).toEqual({ path: `/w/src/${TURNS}`, creature: "lead" })
    expect(list).toHaveLength(5)
  })

  it("is not there for a turn that wrote nothing", () => {
    const messages = [answer({ type: "tool", name: "read", args: { path: "a" }, status: "done" })]
    const { wrapper } = mountInSession(TurnChanges, {
      instance,
      chat: chatWith({}),
      props: { messages, index: 0, creature: "lead" },
    })
    expect(find(wrapper, "turn-changes").exists()).toBe(false)
  })
})

describe("FilePage", () => {
  it("asks about tapped lines, or about the whole file", async () => {
    const file = { path: "/w/src/a.py", content: "one\ntwo\nthree\n" }
    api.get.mockImplementation((route) =>
      route === "/files/read" ? Promise.resolve({ data: file }) : new Promise(() => {}),
    )
    const payload = { path: "src/a.py", scope: { session: "g1", creature: "worker" } }
    const { wrapper, ctx } = mountInSession(FilePage, {
      instance,
      chat: chatWith({}),
      props: { payload },
    })
    await flushPromises()
    const asked = () => ctx.column.attachments.value.map((one) => pointedFile(one.existingPart))
    await tap(wrapper, "file-ask")
    expect(asked()).toEqual([{ path: "src/a.py", machine: "", place: null }])
    const row = (n) => wrapper.get(`[data-line='${n}']`)
    await row(3).trigger("click")
    await row(2).trigger("click")
    expect(wrapper.findAll(".kt-file-code__row--marked")).toHaveLength(2)
    await tap(wrapper, "file-ask-lines")
    expect(asked()[1].place).toEqual({ lines: [2, 3], text: "two\nthree" })
    await tap(wrapper, "file-unpick")
    expect(find(wrapper, "file-ask-bar").exists()).toBe(false)
  })

  it("opens a file of this phone in its Files app, or says where that has it", async () => {
    const lies = (path) =>
      api.get.mockImplementation((route) =>
        route === "/files/read"
          ? Promise.resolve({ data: { path, content: "one" } })
          : new Promise(() => {}),
      )
    lies("/w/src/a.py")
    const opened = []
    const phone = { at: window.location.origin, app: true }
    window.KohakuBridge = {
      place: () => JSON.stringify({ phone: phone.at }),
      hand: (what, given) => {
        const { path } = JSON.parse(given)
        if (what === "filesHave") return JSON.stringify({ ok: path.startsWith("/w/") })
        if (what === "filesShow" && phone.app) opened.push(path)
        return JSON.stringify({ ok: phone.app })
      },
    }
    const page = async (path, at = "_host") => {
      const creatures = instance.creatures.map((one) => ({ ...one, home_node: at }))
      const { wrapper } = mountInSession(FilePage, {
        instance: { ...instance, creatures },
        chat: chatWith({}),
        props: { payload: { path, scope: { session: "g1", creature: "worker" } } },
      })
      await flushPromises()
      return wrapper
    }
    try {
      await tap(await page("src/a.py"), "file-phone-files")
      expect(opened).toEqual(["/w/src/a.py"])
      expect(document.querySelector(".el-message")).toBe(null)
      phone.app = false
      await tap(await page("src/a.py"), "file-phone-files")
      await flushPromises()
      expect(document.querySelector(".el-message").textContent).toContain("KohakuTerrarium")

      phone.app = true
      const has = async (...where) => find(await page(...where), "file-phone-files").exists()
      // One of KT's own beside the folders, one of another machine, and a computer's page.
      lies("/kt/keys.yaml")
      expect(await has("/kt/keys.yaml")).toBe(false)
      lies("/w/src/a.py")
      expect(await has("src/a.py", "gpu-box")).toBe(false)
      phone.at = "http://somewhere.else"
      expect(await has("src/a.py")).toBe(false)
    } finally {
      delete window.KohakuBridge
    }
  })
})
