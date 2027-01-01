// What the messages of a creature offer while its machine is away.
import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { nextTick } from "vue"

import ChatMessage from "@/features/chat/message/ChatMessage.vue"
import { useChatStore } from "@/features/chat/store/chat"
import { SETTLE_MS } from "@/state/waiting/useSettledTap"

const ASK = {
  id: "q1",
  role: "ui_event",
  uiEventType: "confirm",
  eventId: "e1",
  interactive: true,
  payload: { prompt: "Allow bash?", options: [{ id: "allow", label: "Allow" }] },
}
const SAID = { id: "m1", role: "user", content: "hello", turnIndex: 1, branchId: 1 }
const TWO_ANSWERS = {
  branchAnchor: "assistant",
  assistantBranchCount: 2,
  currentAssistantIdx: 1,
  assistantBranches: [1, 2],
}
const REPLY = {
  ...TWO_ANSWERS,
  id: "m2",
  role: "assistant",
  turnIndex: 1,
  parts: [{ type: "text", content: "hi" }],
}

describe("the messages of a creature whose machine is away", () => {
  let store

  beforeEach(() => {
    setActivePinia(createPinia())
    store = useChatStore()
    store._instanceId = "instance"
    store.activeTab = "far"
    store.messagesByTab.far = [SAID, REPLY, { ...ASK }]
  })

  const row = (index) =>
    mount(ChatMessage, {
      props: { message: store.messagesByTab.far[index], messageIdx: index, tabId: "far" },
      global: { stubs: { MarkdownRenderer: true } },
    })
  const labels = (w) => w.findAll(".msg-action-btn").map((b) => b.attributes("aria-label"))

  it("say under the answer which machine has not got what it passed on", async () => {
    const said = { ...REPLY, id: "m3", turnIndex: 2 }
    store.messagesByTab.far = [SAID, REPLY, { ...SAID, id: "q2", turnIndex: 2 }, said]
    const [first, second] = [row(1), row(3)]
    const lines = (w) => w.findAll("[data-test='output-waits']").map((line) => line.text())
    const tell = async (outputs) => {
      store._onMessage({ type: "output_waits", source: "far", outputs })
      await nextTick()
      return [lines(first), lines(second)]
    }
    const desk = { turn: 1, to: "ann", machine: "desk" }
    expect(await tell([desk, { ...desk, to: "bob" }])).toEqual([
      ["Not on desk yet: the message arrives there once it is back."],
      [],
    ])
    expect(await tell([{ turn: 2, to: "ann", machine: "" }])).toEqual([
      [],
      ["The team is just coming back. The message arrives with it."],
    ])
    expect(await tell([])).toEqual([[], []])
  })

  it("offer no edit and no regenerate until it is back, but copying and earlier versions", async () => {
    const [said, reply] = [row(0), row(1)]
    expect(labels(said)).toEqual(["Copy message", "Edit and rerun message"])
    const all = labels(reply)
    store.awayByTab = { far: "desk" }
    await nextTick()
    expect(labels(said)).toEqual(["Copy message"])
    const left = labels(reply)
    expect(all.filter((label) => !left.includes(label))).toEqual(["Regenerate response"])
    expect(left).toHaveLength(all.length - 1)
    expect(left).toHaveLength(3)
    store.awayByTab = { near: "desk" }
    await nextTick()
    expect(labels(said)).toHaveLength(2)
    expect(labels(reply)).toEqual(all)
  })

  it("lead to what the machine did alone, and back", async () => {
    const at = { type: "user_message", turn_index: 1, parent_branch_path: [] }
    store.eventsByTab.far = [
      { ...at, event_id: 1, branch_id: 1, content: "here" },
      { ...at, event_id: 2, branch_id: 2, content: "alone" },
      { type: "file_note", event_id: 3, kind: "away", machine: "desk", turn: 1, here: 1, there: 2 },
    ]
    store.branchViewByTab.far = { 1: 1 }
    store._rebuildMessages("far")
    const said = () => store.messagesByTab.far.map((one) => one.content || one.role)
    expect(said()).toEqual(["file_note", "here"])
    const line = row(0)
    await line.get("button").trigger("click")
    expect(said()).toEqual(["file_note", "alone"])
    await line.get("button").trigger("click")
    expect(said()).toEqual(["file_note", "here"])
  })

  describe("a question that the machine was answering", () => {
    const at = { turn_index: 1, parent_branch_path: [] }
    const ASKED = { ...at, type: "user_message", event_id: 1, branch_id: 1, content: "steps" }
    const NOTE = { type: "file_note", event_id: 2, kind: "answering", machine: "desk" }
    const CUT = [ASKED, { ...NOTE, turn: 1, branch: 1, waits: true }]
    const AGAIN = { ...ASKED, event_id: 3, branch_id: 2 }
    const AWAY = { type: "file_note", event_id: 4, kind: "away", machine: "desk", turn: 1 }
    const roles = () => store.messagesByTab.far.map((one) => one.role)
    const replay = (events, view = {}) => {
      store.eventsByTab.far = events
      store.branchViewByTab.far = view
      store._rebuildMessages("far")
    }

    it("says so with a button that answers again, until something is said", async () => {
      replay(CUT)
      expect(roles()).toEqual(["user", "file_note"])
      const line = row(1)
      expect(line.text()).toContain("desk")
      const again = vi.spyOn(store, "regenerateLastResponse").mockResolvedValue({})
      await line.get("button").trigger("click")
      expect(again.mock.calls).toEqual([[{ turnIndex: 1, tabId: "far" }]])

      store.messagesByTab.far.push({ id: "c1", role: "command_result", content: "" })
      await nextTick()
      expect(line.get("article").element.style.display).toBe("")
      store.messagesByTab.far.push({ id: "u2", role: "user", content: "never mind" })
      await nextTick()
      expect(line.get("article").element.style.display).toBe("none")
    })

    it("has no button where nothing can be answered", () => {
      replay(CUT)
      store.capabilitiesByTab = { far: { history_edit: false } }
      expect(row(1).text()).toContain("desk")
      expect(row(1).find("button").exists()).toBe(false)
    })

    it.each([
      ["answered again here", [...CUT, AGAIN], { 1: 2 }, 0],
      ["looked at again after that", [...CUT, AGAIN], { 1: 1 }, 1],
      ["answered by the machine", [...CUT, AGAIN, { ...AWAY, here: null, there: 2 }], { 1: 1 }, 0],
    ])("%s", (_name, events, view, lines) => {
      replay(events, view)
      const notes = store.messagesByTab.far.filter((one) => one.note?.kind === "answering")
      expect(notes).toHaveLength(lines)
    })
  })

  it("keep an edit that was begun, and say that it waits", async () => {
    const w = row(0)
    await w.get('[aria-label="Edit and rerun message"]').trigger("click")
    await w.get("textarea").setValue("hello again")
    store.awayByTab = { far: "desk" }
    await nextTick()
    expect(w.get('[aria-label="Save and rerun"]').attributes("disabled")).toBeDefined()
    expect(w.get('[data-test="edit-away"]').text()).toContain("desk is away")
    store.awayByTab = {}
    await nextTick()
    expect(w.get("textarea").element.value).toBe("hello again")
    expect(w.get('[aria-label="Save and rerun"]').attributes("disabled")).toBeUndefined()
  })

  it("a question can be answered meanwhile, and says when the machine gets it", async () => {
    vi.useFakeTimers()
    const w = row(2)
    await nextTick()
    vi.advanceTimersByTime(SETTLE_MS)
    vi.useRealTimers()
    await nextTick()
    const buttons = () => w.findAll("button").filter((b) => b.text() === "Allow")
    expect(buttons()).toHaveLength(1)
    store.awayByTab = { far: "desk" }
    await nextTick()
    expect(w.text()).toContain("desk gets the answer once it is back")
    await buttons()[0].trigger("click")
    expect(buttons()).toHaveLength(0)
    expect(store.messagesByTab.far[2]).toMatchObject({ repliedActionId: "allow" })
  })
})
