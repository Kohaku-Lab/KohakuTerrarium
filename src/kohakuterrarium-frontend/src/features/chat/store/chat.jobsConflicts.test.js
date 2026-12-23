// PR2 "clear the way": a structured 409 detail with a known conflict code
// localizes into a user-facing error (``chat.conflict.*``); jobs_running
// from the default reject path is one of those codes. ``on_busy: "clear"``
// always ships in the edit/regenerate body; the jobs decision dialog and
// ``on_jobs`` were removed with PR3 (background jobs now follow the
// Claude Code model — the slot closes with an ack, the result arrives
// later as a separate message).
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { useChatStore } from "./chat.js"

function axiosConflict(detail) {
  return Object.assign(new Error("Request failed with status code 409"), {
    response: { status: 409, data: { detail } },
  })
}

function seededStore() {
  const chat = useChatStore()
  chat._instanceId = "graph_1"
  chat._instanceGraphId = "graph_1"
  chat.tabs = ["main"]
  chat.activeTab = "main"
  chat.capabilitiesByTab = { main: null }
  chat.messagesByTab = {
    main: [
      {
        id: "m1",
        role: "user",
        content: "first",
        contentParts: [{ type: "text", text: "first" }],
        turnIndex: 1,
        branchId: 1,
        latestBranch: 1,
        userPosition: 0,
        locator: { eventId: 1, turnIndex: 1, branchId: 1 },
      },
    ],
  }
  return chat
}

beforeEach(() => {
  setActivePinia(createPinia())
})

describe("chat store — jobs_running refusal", () => {
  it("a jobs_running 409 (reject path) surfaces as a localized error", async () => {
    const chat = seededStore()
    const { agentAPI } = await import("@/platform/api/api")
    const editSpy = vi.spyOn(agentAPI, "editMessage").mockRejectedValueOnce(
      axiosConflict({
        code: "jobs_running",
        jobs: [{ job_id: "job-1", name: "research", kind: "research", turn_index: 3 }],
      }),
    )

    const result = await chat.editMessage(0, "edited", { tabId: "main" })
    expect(result.ok).toBe(false)
    expect(result.needsJobsDecision).toBeUndefined()
    expect(result.error).toBe("Background jobs are still running for this conversation.")
    // The submission always asks the backend to clear the way and never
    // carries a jobs policy.
    const payload = editSpy.mock.calls[0][4]
    expect(payload.onBusy).toBe("clear")
    expect(payload.onJobs ?? undefined).toBe(undefined)
    editSpy.mockRestore()
  })

  it("jobs_running without a jobs list is the same localized error", async () => {
    const chat = seededStore()
    const { agentAPI } = await import("@/platform/api/api")
    const editSpy = vi
      .spyOn(agentAPI, "editMessage")
      .mockRejectedValueOnce(axiosConflict({ code: "jobs_running" }))

    const result = await chat.editMessage(0, "edited", { tabId: "main" })
    expect(result.ok).toBe(false)
    expect(result.needsJobsDecision).toBeUndefined()
    expect(result.error).toBe("Background jobs are still running for this conversation.")
    editSpy.mockRestore()
  })

  it("other 409 object codes still surface as localized errors", async () => {
    const chat = seededStore()
    const { agentAPI } = await import("@/platform/api/api")
    const editSpy = vi
      .spyOn(agentAPI, "editMessage")
      .mockRejectedValueOnce(axiosConflict({ code: "turn_active" }))

    const result = await chat.editMessage(0, "edited", { tabId: "main" })
    expect(result.ok).toBe(false)
    expect(result.needsJobsDecision).toBeUndefined()
    expect(result.error).toBe("A reply is still streaming in this conversation.")
    editSpy.mockRestore()
  })

  it("unknown codes fall back to the raw detail message", async () => {
    const chat = seededStore()
    const { agentAPI } = await import("@/platform/api/api")
    const editSpy = vi
      .spyOn(agentAPI, "editMessage")
      .mockRejectedValueOnce(axiosConflict({ code: "mystery_code", message: "raw explanation" }))

    const result = await chat.editMessage(0, "edited", { tabId: "main" })
    expect(result.error).toBe("raw explanation")
    editSpy.mockRestore()
  })
})

describe("chat store — waiting phases", () => {
  it("submits with stopping phase while the tab is processing", async () => {
    const chat = seededStore()
    chat.processingByTab = { main: true }
    const { agentAPI } = await import("@/platform/api/api")
    let release
    const editSpy = vi.spyOn(agentAPI, "editMessage").mockImplementation(
      () =>
        new Promise((resolve) => {
          release = resolve
        }),
    )
    const pending = chat.editMessage(0, "edited", { tabId: "main" })
    await vi.waitFor(() => {
      expect(chat.branchOperationByTab.main?.phase).toBe("stopping")
      expect(typeof release).toBe("function")
    })
    release({ turn_index: 1, branch_id: 2 })
    const result = await pending
    expect(result.ok).toBe(true)
    expect(chat.branchOperationByTab.main.phase).toBe("accepted")
    editSpy.mockRestore()
  })

  it("submits with no compaction phase when a compact message is running", async () => {
    // Editing during compaction is invisible: the backend cancels the
    // compaction itself, so the tab's running compact bubble must not
    // turn the operation into a compaction wait.
    const chat = seededStore()
    chat.messagesByTab.main.push({ id: "c1", role: "compact", status: "running", round: 2 })
    const { agentAPI } = await import("@/platform/api/api")
    let release
    const editSpy = vi.spyOn(agentAPI, "editMessage").mockImplementation(
      () =>
        new Promise((resolve) => {
          release = resolve
        }),
    )
    const pending = chat.editMessage(0, "edited", { tabId: "main" })
    await vi.waitFor(() => {
      expect(chat.branchOperationByTab.main?.phase).toBe("starting")
      expect(typeof release).toBe("function")
    })
    release({ turn_index: 1, branch_id: 2 })
    await pending
    editSpy.mockRestore()
  })
})
