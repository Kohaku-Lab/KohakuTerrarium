import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { _replayEvents, useChatStore } from "./chat.js"

beforeEach(() => {
  setActivePinia(createPinia())
})

describe("chat store — edit/rerun semantic guards", () => {
  it("keeps a newer running turn after an earlier interrupt response", async () => {
    const chat = useChatStore()
    chat._instanceId = "graph_1"
    chat._instanceGraphId = "graph_1"
    chat.activeTab = "main"
    chat.tabs = ["main"]
    chat.processingByTab = { main: true }
    const { terrariumAPI } = await import("@/platform/api/api")
    let finishInterrupt
    const interrupt = vi.spyOn(terrariumAPI, "interruptCreature").mockImplementation(
      () =>
        new Promise((resolve) => {
          finishInterrupt = resolve
        }),
    )
    const history = vi
      .spyOn(terrariumAPI, "getHistory")
      .mockResolvedValue({ events: [], messages: [], is_processing: true })
    const pending = chat.interrupt("main")
    finishInterrupt({ status: "interrupted" })
    await pending
    expect(history).toHaveBeenCalledWith("graph_1", "main")
    expect(chat.processingByTab.main).toBe(true)
    interrupt.mockRestore()
    history.mockRestore()
  })

  it("does not let injected mid-turn rows shift canonical user locators", () => {
    const events = [
      { type: "user_input", event_id: 1, content: "first", turn_index: 1, branch_id: 1 },
      { type: "user_message", event_id: 2, content: "first", turn_index: 1, branch_id: 1 },
      {
        type: "user_input_injected",
        event_id: 3,
        content: "steer",
        turn_index: 1,
        branch_id: 1,
      },
      { type: "turn_end", event_id: 4, content: "a1", turn_index: 1, branch_id: 1 },
      { type: "user_input", event_id: 5, content: "second", turn_index: 2, branch_id: 1 },
      { type: "user_message", event_id: 6, content: "second", turn_index: 2, branch_id: 1 },
    ]

    const replayed = _replayEvents([], events).messages
    const users = replayed.filter((message) => message.role === "user")

    expect(users).toHaveLength(3)
    expect(users[0]).toMatchObject({ content: "first", turnIndex: 1, userPosition: 0 })
    expect(users[1]).toMatchObject({ content: "steer", turnIndex: 1, injectedMidTurn: true })
    expect(users[1].userPosition).toBeUndefined()
    expect(users[2]).toMatchObject({ content: "second", turnIndex: 2, userPosition: 1 })

    const chat = useChatStore()
    chat.messagesByTab = { main: replayed }
    const secondUserIdx = replayed.findIndex((message) => message.content === "second")
    expect(chat._conversationUserPosition("main", secondUserIdx)).toBe(1)
  })

  it("keeps optimistic edit and rollback on the owning tab after active-tab changes", async () => {
    const chat = useChatStore()
    chat._instanceId = "graph_1"
    chat._instanceGraphId = "graph_1"
    chat.tabs = ["main", "other", "observer"]
    chat.activeTab = "other"
    const originalEvents = [
      { type: "user_input", event_id: 1, content: "main draft", turn_index: 1, branch_id: 1 },
      {
        type: "user_message",
        event_id: 2,
        content: "main draft",
        turn_index: 1,
        branch_id: 1,
      },
      { type: "processing_end", event_id: 3, turn_index: 1, branch_id: 1 },
    ]
    const originalMainMessages = _replayEvents([], originalEvents).messages
    const expectedMainMessages = JSON.parse(JSON.stringify(originalMainMessages))
    chat.messagesByTab = {
      main: originalMainMessages,
      other: [{ id: "other-user", role: "user", content: "other draft", turnIndex: 1 }],
      observer: [{ id: "observer-user", role: "user", content: "observer draft", turnIndex: 1 }],
    }
    chat.eventsByTab = { main: [...originalEvents] }
    chat.branchViewByTab = { main: { 1: 1 } }
    chat.processingByTab = { main: false, other: false, observer: false }

    const { agentAPI } = await import("@/platform/api/api")
    let rejectEdit
    const editSpy = vi.spyOn(agentAPI, "editMessage").mockImplementation(
      () =>
        new Promise((resolve, reject) => {
          rejectEdit = reject
        }),
    )

    const editPromise = chat.editMessage(0, "edited main draft", {
      tabId: "main",
      turnIndex: 1,
      userPosition: 0,
      latestBranch: 1,
    })

    await vi.waitFor(() => expect(editSpy).toHaveBeenCalledOnce())
    expect(editSpy).toHaveBeenCalledWith(
      "graph_1",
      "main",
      0,
      "edited main draft",
      expect.objectContaining({ turnIndex: 1, userPosition: 0 }),
    )
    expect(JSON.stringify(chat.messagesByTab.main)).toContain("edited main draft")
    expect(chat.messagesByTab.other[0].content).toBe("other draft")
    expect(chat.messagesByTab.observer[0].content).toBe("observer draft")

    chat.activeTab = "observer"
    rejectEdit(Object.assign(new Error("edit conflict"), { response: { status: 409 } }))
    const result = await editPromise

    expect(result.ok).toBe(false)
    expect(chat.messagesByTab.main).toEqual(expectedMainMessages)
    expect(chat.eventsByTab.main).toEqual(originalEvents)
    expect(chat.branchViewByTab.main).toEqual({ 1: 1 })
    expect(chat.processingByTab.main).toBe(false)
    expect(chat.messagesByTab.other[0].content).toBe("other draft")
    expect(chat.messagesByTab.observer[0].content).toBe("observer draft")
    expect(chat.branchOperationByTab.main).toBeNull()
    expect(chat.branchOperationErrorByTab.main).toBe("edit conflict")
    expect(chat.branchOperationByTab.other).toBeUndefined()

    editSpy.mockRestore()
    chat._clearBranchResyncTimers()
  })

  it("reports the backend detail of a 409 instead of the axios status text", async () => {
    const chat = useChatStore()
    chat._instanceId = "graph_1"
    chat._instanceGraphId = "graph_1"
    chat.tabs = ["main"]
    chat.activeTab = "main"
    const events = [
      { type: "user_input", event_id: 1, content: "main draft", turn_index: 1, branch_id: 1 },
      { type: "user_message", event_id: 2, content: "main draft", turn_index: 1, branch_id: 1 },
      { type: "processing_end", event_id: 3, turn_index: 1, branch_id: 1 },
    ]
    chat.messagesByTab = { main: _replayEvents([], events).messages }
    chat.eventsByTab = { main: [...events] }
    chat.branchViewByTab = { main: { 1: 1 } }
    chat.processingByTab = { main: false }

    const { agentAPI } = await import("@/platform/api/api")
    const detail = "This creature's harness owns its conversation history"
    const editSpy = vi.spyOn(agentAPI, "editMessage").mockRejectedValue(
      Object.assign(new Error("Request failed with status code 409"), {
        response: { status: 409, data: { detail } },
      }),
    )

    const result = await chat.editMessage(0, "edited main draft", {
      tabId: "main",
      turnIndex: 1,
      userPosition: 0,
      latestBranch: 1,
    })

    expect(result.ok).toBe(false)
    expect(chat.branchOperationErrorByTab.main).toBe(detail)

    editSpy.mockRestore()
    chat._clearBranchResyncTimers()
  })

  it("falls back to the thrown error's message when no backend detail exists", async () => {
    const chat = useChatStore()
    chat._instanceId = "graph_1"
    chat._instanceGraphId = "graph_1"
    chat.tabs = ["main"]
    chat.activeTab = "main"
    const events = [
      { type: "user_input", event_id: 1, content: "main draft", turn_index: 1, branch_id: 1 },
      { type: "user_message", event_id: 2, content: "main draft", turn_index: 1, branch_id: 1 },
      { type: "processing_end", event_id: 3, turn_index: 1, branch_id: 1 },
    ]
    chat.messagesByTab = { main: _replayEvents([], events).messages }
    chat.eventsByTab = { main: [...events] }
    chat.branchViewByTab = { main: { 1: 1 } }
    chat.processingByTab = { main: false }

    const { agentAPI } = await import("@/platform/api/api")
    const editSpy = vi
      .spyOn(agentAPI, "editMessage")
      .mockRejectedValue(new Error("Request failed with status code 500"))

    const result = await chat.editMessage(0, "edited main draft", {
      tabId: "main",
      turnIndex: 1,
      userPosition: 0,
      latestBranch: 1,
    })

    expect(result.ok).toBe(false)
    expect(chat.branchOperationErrorByTab.main).toBe("Request failed with status code 500")

    editSpy.mockRestore()
    chat._clearBranchResyncTimers()
  })

  it("refuses edit/regenerate/rewind on tabs whose creature cannot edit history", async () => {
    const chat = useChatStore()
    chat._instanceId = "graph_1"
    chat._instanceGraphId = "graph_1"
    chat.tabs = ["main", "harness"]
    chat.activeTab = "harness"
    chat.capabilitiesByTab = { harness: { history_edit: false }, main: null }

    expect(chat.historyEditSupported("harness")).toBe(false)
    expect(chat.historyEditSupported("main")).toBe(true)
    expect(chat.historyEditSupported("unknown")).toBe(true)
    expect(chat.historyEditSupported(null)).toBe(true)

    const { agentAPI } = await import("@/platform/api/api")
    const editSpy = vi.spyOn(agentAPI, "editMessage").mockResolvedValue({})
    const regenSpy = vi.spyOn(agentAPI, "regenerate").mockResolvedValue({})
    const rewindSpy = vi.spyOn(agentAPI, "rewindTo").mockResolvedValue({})

    const blocked = await chat.editMessage(0, "nope", { tabId: "harness" })
    expect(blocked.ok).toBe(false)
    expect(blocked.error).toContain("cannot edit")

    const blockedRegen = await chat.regenerateLastResponse({ tabId: "harness" })
    expect(blockedRegen.ok).toBe(false)
    expect(blockedRegen.error).toContain("cannot regenerate")

    await chat.rewindTo(0)
    expect(chat.branchOperationErrorByTab.harness).toContain("cannot rewind")

    expect(editSpy).not.toHaveBeenCalled()
    expect(regenSpy).not.toHaveBeenCalled()
    expect(rewindSpy).not.toHaveBeenCalled()

    editSpy.mockRestore()
    regenSpy.mockRestore()
    rewindSpy.mockRestore()
  })

  it("rewind failures record a message without clearing an in-flight branch operation", async () => {
    const chat = useChatStore()
    chat._instanceId = "graph_1"
    chat._instanceGraphId = "graph_1"
    chat.tabs = ["main", "harness"]
    chat.activeTab = "harness"
    chat.capabilitiesByTab = { harness: { history_edit: false }, main: null }

    // An edit is running on the same tab: its busy marker must survive
    // both the rewind guard and a failed rewind call.
    chat.branchOperationByTab = { harness: { kind: "edit", turnIndex: 1 } }
    const busyBefore = chat.branchOperationByTab.harness

    await chat.rewindTo(0)
    expect(chat.branchOperationErrorByTab.harness).toContain("cannot rewind")
    expect(chat.branchOperationByTab.harness).toBe(busyBefore)

    const { agentAPI } = await import("@/platform/api/api")
    const rewindSpy = vi.spyOn(agentAPI, "rewindTo").mockRejectedValue(
      Object.assign(new Error("Request failed with status code 409"), {
        response: { status: 409, data: { detail: "harness owns this conversation" } },
      }),
    )
    chat.capabilitiesByTab = { harness: null }
    chat.branchOperationErrorByTab.harness = null

    await chat.rewindTo(0)
    expect(chat.branchOperationErrorByTab.harness).toBe("harness owns this conversation")
    expect(chat.branchOperationByTab.harness).toBe(busyBefore)

    rewindSpy.mockRestore()
  })
})
