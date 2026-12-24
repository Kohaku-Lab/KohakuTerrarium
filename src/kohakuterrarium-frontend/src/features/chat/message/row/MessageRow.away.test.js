// What the messages of a creature offer while its machine is away.
import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { nextTick } from "vue"

import ChatMessage from "@/features/chat/message/ChatMessage.vue"
import { useChatStore } from "@/features/chat/store/chat"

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

  it("show a question without its buttons, and never as answered", async () => {
    store._ws = { readyState: WebSocket.OPEN, send: vi.fn() }
    const w = row(2)
    const buttons = () => w.findAll("button").filter((b) => b.text() === "Allow")
    expect(buttons()).toHaveLength(1)
    store.awayByTab = { far: "desk" }
    await nextTick()
    expect(buttons()).toHaveLength(0)
    expect(w.text()).toContain("can be answered once desk is back")
    expect(store.submitUIReply("far", "e1", "allow", {})).toBe(false)
    store.awayByTab = {}
    await nextTick()
    expect(buttons()).toHaveLength(1)
    await buttons()[0].trigger("click")
    expect(JSON.parse(store._ws.send.mock.calls[0][0])).toMatchObject({ action_id: "allow" })
  })
})
