import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { defineComponent, h, reactive, ref } from "vue"

vi.mock("@/platform/api/api", () => {
  const readFile = vi.fn()
  return {
    default: { get: vi.fn() },
    filesAPI: { readFile, getTree: vi.fn(async () => null), at: () => ({ readFile }) },
    terrariumAPI: {
      getUndone: vi.fn(),
      undoChanges: vi.fn(),
      getChanges: vi.fn(),
      getDiff: vi.fn(),
    },
    agentAPI: {},
    sessionAPI: {},
    settingsAPI: { getUIPrefs: vi.fn(async () => ({})), updateUIPrefs: vi.fn(async () => ({})) },
  }
})

import { changeHunks, findChange } from "@/features/chat/tools/change/changeHunks"
import ToolCallBlock from "@/features/chat/tools/ToolCallBlock.vue"
import TurnChanges from "@/features/chat/changes/TurnChanges.vue"
import { provideChanges } from "@/features/session/model/changes/provideChanges"
import { useFileMarks } from "@/features/session/model/changes/fileMarks"
import { createSessionV2, provideSessionV2 } from "@/features/session/model/sessionContext"
import { useEditorLink } from "@/features/session/model/editor/useEditorLink"
import { useEditorStore } from "@/features/editor/editor"
import { filesAPI, terrariumAPI } from "@/platform/api/api"

import WorkspaceTab from "./WorkspaceTab.vue"

const CART = "/w/cart.py"
const lines = (from, to) =>
  Array.from({ length: to - from + 1 }, (_, i) => `line ${from + i}\n`).join("")
const place = (at, old, text, gap = 0) => ({
  at,
  old,
  new: text,
  above: lines(at - 3 + gap, at - 1 + gap),
  below: lines(at + 1 + gap, at + 3 + gap),
})
// Line 5 is another one, line 15 is gone.
const EDIT = {
  id: "e1",
  path: CART,
  hunks: [
    place(5, "line 5\n", "LINE 5\n"),
    { at: 15, old: "line 15\n", new: "", above: lines(12, 14), below: lines(16, 18) },
  ],
}
const MADE = { id: "m1", path: "/w/new.py", made: { lines: 1, digest: "d" } }
const AFTER = lines(1, 4) + "LINE 5\n" + lines(6, 14) + lines(16, 20)

const call = (name, args, change) => ({
  type: "tool",
  id: `${name}-1`,
  name,
  args,
  status: "done",
  result: "Edited",
  resultMeta: change ? { change } : {},
  children: [],
})
const MESSAGES = [
  { id: "u", role: "user", content: "go" },
  {
    id: "a",
    role: "assistant",
    parts: [
      call("edit", { path: "cart.py" }, EDIT),
      call("write", { path: "new.py", content: "fresh\n" }, MADE),
      call("bash", { command: "make all" }),
    ],
  },
]

const MonacoEditor = defineComponent({
  name: "MonacoEditor",
  props: ["content", "changes", "change"],
  emits: ["pick"],
  setup: (_, { slots, expose }) => {
    expose({ reveal() {} })
    return () => h("div", slots.change?.())
  },
})

let disk
let undone
let refuse
let onTheWay
let ctx
let wrapper

beforeEach(async () => {
  setActivePinia(createPinia())
  localStorage.clear()
  disk = { [CART]: AFTER, "/w/new.py": "fresh\n" }
  undone = new Set()
  refuse = {}
  onTheWay = () => {}
  filesAPI.readFile.mockImplementation(async (path) => {
    if (!(path in disk)) throw { response: { status: 404 } }
    return { path, content: disk[path] }
  })
  terrariumAPI.getUndone.mockImplementation(async () => [...undone])
  terrariumAPI.getChanges.mockResolvedValue({
    root: "/w",
    files: [{ path: "cart.py", status: "modified" }],
  })
  terrariumAPI.getDiff.mockResolvedValue({
    hunks: [
      { old_start: 5, old_lines: 1, new_start: 5, new_lines: 1 },
      { old_start: 15, old_lines: 1, new_start: 14, new_lines: 0 },
    ],
  })
  terrariumAPI.undoChanges.mockImplementation(async (_s, _c, { changes, again, texts }) => {
    onTheWay()
    await flushPromises()
    const answer = { done: [], refused: [], texts: {} }
    for (const change of changes)
      for (const n of change.only) {
        const key = `${change.id}:${n}`
        if (refuse[key]) answer.refused.push({ key, path: change.path, reason: refuse[key] })
        else {
          answer.done.push(key)
          if (again) undone.delete(key)
          else undone.add(key)
        }
      }
    const back = (text) => text.replace("LINE 5\n", "line 5\n")
    if (undone.has("e1:0")) {
      disk[CART] = back(disk[CART])
      for (const [path, text] of Object.entries(texts)) answer.texts[path] = back(text)
    }
    return answer
  })
  await open()
})

afterEach(() => {
  wrapper.unmount()
  delete window.ktEditor
})

async function open() {
  const Chat = defineComponent({
    setup() {
      provideChanges(() => "alice")
      return () => [
        h(ToolCallBlock, { tc: MESSAGES[1].parts[0], expanded: true }),
        h(TurnChanges, { messages: MESSAGES, index: 1, creature: "alice" }),
      ]
    },
  })
  const Host = defineComponent({
    setup() {
      ctx = provideSessionV2(
        createSessionV2({
          instance: ref({ id: "g1", pwd: "/w", creatures: [{ name: "alice", pwd: "/w" }] }),
          instanceId: ref("g1"),
          chat: reactive({
            activeTab: "alice",
            _rootSourceName: "",
            messagesByTab: { alice: MESSAGES },
          }),
        }),
      )
      ctx.setTab("workspace")
      useEditorLink(ctx)
      return () => h(WorkspaceTab)
    },
  })
  wrapper = mount(Host, {
    global: { stubs: { MonacoEditor, ChatColumn: Chat, FileColumn: true } },
  })
  wrapper.getComponent({ name: "FileColumn" }).vm.$emit("open-file", "cart.py")
  await flushPromises()
}

/** Stand in for the extension: what the page told it, and a way to say something to the page. */
function vsCode() {
  const told = []
  const heard = {}
  window.ktEditor = {
    tell: (kind, fields) => told.push({ kind, ...fields }),
    ask: async (kind, fields) => told.push({ kind, ...fields }),
    on: (kind, listener) => {
      heard[kind] = listener
      return () => delete heard[kind]
    },
  }
  return {
    last: (kind) => told.findLast((one) => one.kind === kind),
    async say(kind, fields) {
      heard[kind](fields)
      await flushPromises()
    },
  }
}

const monaco = () => wrapper.getComponent(MonacoEditor)
const marks = () =>
  monaco()
    .props("changes")
    .map(({ from, to }) => [from, to])
const undoIn = async (where) => {
  await wrapper.get(`${where} [data-test=undo]`).trigger("click")
  await flushPromises()
}

const counts = (where) => wrapper.get(`${where} [data-test=change-counts]`).text()

describe("what a creature changed", () => {
  it("is marked in the file, and one place, a file or the turn is taken back everywhere", async () => {
    expect(marks()).toEqual([
      [5, 5],
      [15, 14],
    ])
    const files = useFileMarks(ctx)
    expect(files.changed(CART)).toBe(true)
    expect(counts("[data-test=change-body]")).toBe("+1\u00a0−2")
    expect(counts("[data-test=turn-changes]")).toBe("+2\u00a0−2")

    // Unsaved text of the user goes on: the marks move with it, and it stays.
    const editor = useEditorStore()
    editor.updateContent(CART, `mine\n${AFTER}`, editor.openFiles[CART])
    await flushPromises()
    expect(marks()).toEqual([
      [6, 6],
      [16, 15],
    ])
    monaco().vm.$emit("pick", "e1:0")
    await flushPromises()
    await undoIn("[data-test=change-strip]")
    expect(editor.openFiles[CART]).toMatchObject({
      content: `mine\n${AFTER.replace("LINE 5", "line 5")}`,
      diskContent: AFTER.replace("LINE 5", "line 5"),
      dirty: true,
    })
    expect(marks()).toEqual([[16, 15]])
    expect(counts("[data-test=change-body]")).toBe("−1")
    expect(counts("[data-test=turn-changes]")).toBe("+1\u00a0−1")

    // The user writes over the last place while it is on the way: the refusal is still said.
    refuse["e1:1"] = "changed"
    const kept = editor.openFiles[CART].content
    onTheWay = () => editor.updateContent(CART, "mine\n", editor.openFiles[CART])
    await undoIn("[data-test=change-bar]")
    expect(marks()).toEqual([])
    expect(editor.openFiles[CART].content).toBe("mine\n")
    expect(wrapper.get("[data-test=change-bar-problem]").text()).not.toBe("")
    refuse = {}
    onTheWay = () => {}
    editor.updateContent(CART, kept, editor.openFiles[CART])

    // The turn takes back what is left, and says what the command did stays, closed as well.
    const line = wrapper.get("[data-test=turn-changes]")
    expect(line.find("[data-test=turn-changes-list]").exists()).toBe(false)
    expect(line.find("[data-test=turn-changes-commands]").exists()).toBe(true)
    await wrapper.get("[data-test=turn-changes-toggle]").trigger("click")
    expect(wrapper.get("[data-test=commands-stay]").text()).toContain("make all")
    await undoIn("[data-test=turn-changes]")
    expect([...undone].sort()).toEqual(["e1:0", "e1:1", "m1:0"])
    expect(marks()).toEqual([])
    expect(files.changed(CART)).toBe(false)
    expect(counts("[data-test=turn-changes]")).toBe("")

    // Made again, the new file brings its text along.
    await undoIn("[data-test=turn-changes]")
    expect(undone.size).toBe(0)
    expect(counts("[data-test=turn-changes]")).toBe("+2\u00a0−2")
    const { changes } = terrariumAPI.undoChanges.mock.calls.at(-1)[2]
    expect(changes.map((one) => one.path)).toEqual([CART, "/w/new.py"])
    expect(changes[1].made.text).toBe("fresh\n")
  })

  it("is marked in VS Code's own editor and taken back there, around text that is not saved", async () => {
    wrapper.unmount()
    const code = vsCode()
    await open()
    expect(code.last("watch").paths).toContain(CART)

    const text = `mine\n${AFTER}`
    await code.say("text", { path: CART, version: 7, text, saved: AFTER, unsaved: true })
    expect(code.last("marks")).toMatchObject({
      path: CART,
      version: 7,
      marks: [
        { id: "e1:0", from: 6, to: 6, by: "alice", before: "line 5\n" },
        { id: "e1:1", from: 16, to: 15, by: "alice", before: "line 15\n" },
      ],
    })

    await code.say("undo", { path: CART, id: "e1:0" })
    expect(code.last("put-text")).toMatchObject({
      path: CART,
      was: text,
      text: text.replace("LINE 5", "line 5"),
    })
    expect(disk[CART]).toBe(AFTER.replace("LINE 5", "line 5"))
  })

  it("has no marks once it is committed", async () => {
    terrariumAPI.getChanges.mockResolvedValue({ root: "/w", files: [] })
    const files = useFileMarks(ctx)
    await files.refresh()
    await flushPromises()
    expect(marks()).toEqual([])
    expect(files.changed(CART)).toBe(false)
  })
})

describe("the places of a change", () => {
  const near = { ...EDIT, hunks: [place(5, "a\nb\n", "A\n"), place(7, "", "NEW\n", -1)] }

  it("are numbered in both texts and share no line", () => {
    const [first, second] = changeHunks(near)
    const numbers = ({ lines: rows }) => rows.map((row) => [row.old, row.new])
    expect(numbers(first)).toEqual([
      [2, 2],
      [3, 3],
      [4, 4],
      [5, null],
      [6, null],
      [null, 5],
      [7, 6],
    ])
    expect(numbers(second)).toEqual([
      [null, 7],
      [8, 8],
      [9, 9],
      [10, 10],
    ])
  })

  it.each([
    ["the same lines twice: the one with its surroundings", "x\nLINE 5\n" + AFTER, 0, [7, 7]],
    ["changed since", AFTER.replace("LINE 5", "LINE five"), 0, null],
    ["a gap whose surroundings are gone", "a\nb\nc\n", 1, null],
  ])("%s", (_, text, n, found) => {
    const at = findChange(text.split("\n"), EDIT.hunks[n])
    expect(at && [at.from, at.to]).toEqual(found)
  })
})
