import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { effectScope, h, reactive } from "vue"

const conversations = reactive({ liveRows: [], fetchAll: vi.fn(async () => {}) })
vi.mock("@/state/sessions/conversations", () => ({
  useConversationsStore: () => conversations,
}))
vi.mock("@/platform/api/api", () => ({ terrariumAPI: { listCreatureJobs: vi.fn() } }))

import { jobsById, useUnseenWork } from "./useUnseenWork"
import { mountInSession, phoneChat } from "@/features/session/testing/phoneHost"
import { terrariumAPI } from "@/platform/api/api"

const Probe = {
  setup() {
    return () => h("i")
  },
}
const running = { state: "running" }
const row = (worker, lead = running) => [
  {
    runtime_id: "g1",
    creatures: [
      { name: "worker", creature_id: "w1", turn: worker },
      { name: "lead", creature_id: "l1", turn: lead },
    ],
  },
]
const scopes = []
const start = (chat) => {
  const { ctx } = mountInSession(Probe, { chat })
  const scope = effectScope()
  scopes.push(scope)
  scope.run(() => useUnseenWork(ctx))
  return flushPromises()
}
const chatWith = (extra) => phoneChat({ wsStatus: "open", noteWork: vi.fn(), ...extra })

afterEach(() => scopes.splice(0).forEach((scope) => scope.stop()))

beforeEach(() => {
  vi.clearAllMocks()
  setActivePinia(createPinia())
  terrariumAPI.listCreatureJobs.mockResolvedValue([
    { job_id: "python_1", job_type: "tool", type_name: "python", duration: 3, background: true },
  ])
  conversations.liveRows = row(running)
})

describe("useUnseenWork", () => {
  it("asks once for the creature at work nobody was told of, not for the open one", async () => {
    const chat = chatWith()
    await start(chat)
    expect(terrariumAPI.listCreatureJobs.mock.calls).toEqual([["g1", "w1"]])
    expect(chat.noteWork).toHaveBeenCalledWith("worker", {
      python_1: expect.objectContaining({ name: "python", type: "tool", promotable: false }),
    })
    conversations.liveRows = row(running)
    await flushPromises()
    expect(terrariumAPI.listCreatureJobs).toHaveBeenCalledTimes(1)
  })

  it("counts a turn that waits for the user, but not a question asked outside a turn", async () => {
    const waiting = { state: "waiting" }
    conversations.liveRows = row(waiting)
    conversations.liveRows[0].creatures[0].is_processing = true
    const chat = chatWith()
    await start(chat)
    expect(chat.noteWork).toHaveBeenCalledWith("worker", expect.anything())

    conversations.liveRows = row(waiting)
    const other = chatWith()
    await start(other)
    expect(other.noteWork).not.toHaveBeenCalled()
  })

  it("asks nothing before the chat is connected or when its state is known", async () => {
    await start(chatWith({ processingByTab: { worker: false } }))
    await start(chatWith({ wsStatus: "connecting" }))
    expect(terrariumAPI.listCreatureJobs).not.toHaveBeenCalled()
  })

  it("believes a fresh answer over an old list", async () => {
    conversations.fetchAll.mockImplementationOnce(
      async () => (conversations.liveRows = row({ state: "completed" })),
    )
    const chat = chatWith()
    await start(chat)
    expect(chat.noteWork).not.toHaveBeenCalled()
  })
})

it("jobsById keeps one entry per job and counts back to its start", () => {
  const sub = { job_id: "a", job_type: "subagent", type_name: "explore", duration: 2 }
  expect(jobsById([sub, sub], 10_000)).toEqual({
    a: { name: "explore", type: "subagent", startedAt: 8000, promotable: true },
  })
})
