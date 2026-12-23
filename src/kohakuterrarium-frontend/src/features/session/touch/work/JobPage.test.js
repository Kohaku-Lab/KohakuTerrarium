import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/platform/navigation/useOpeningTap", () => ({ useOpeningTap: () => () => {} }))
vi.mock("@/platform/api/api", () => ({
  terrariumAPI: {
    stopCreatureTask: vi.fn().mockResolvedValue({}),
    getSubagentConversation: vi
      .fn()
      .mockResolvedValue({ messages: [{ role: "user", content: "find the callers" }] }),
  },
  sessionAPI: {},
  settingsAPI: { getUIPrefs: vi.fn(), updateUIPrefs: vi.fn() },
}))

import JobPage from "./JobPage.vue"
import JobsList from "./JobsList.vue"
import { mountInSession, phoneChat } from "@/features/session/testing/phoneHost"
import { terrariumAPI } from "@/platform/api/api"

const bash = {
  type: "tool",
  kind: "tool",
  name: "bash",
  jobId: "bash_1",
  args: { command: "pytest -q" },
  status: "running",
  result: "",
}

function chatWith(extra = {}) {
  return phoneChat({
    runningJobs: {
      bash_1: { name: "bash", type: "tool", tab: "worker", startedAt: Date.now() - 5000 },
    },
    messagesByTab: { worker: [{ role: "assistant", parts: [{ ...bash }] }], root: [] },
    ...extra,
  })
}
const has = (wrapper, name) => wrapper.find(`[data-test='${name}']`).exists()
const tap = (wrapper, name) => wrapper.find(`[data-test='${name}']`).trigger("click")

beforeEach(() => {
  setActivePinia(createPinia())
  vi.clearAllMocks()
})

describe("JobPage", () => {
  it("shows a running call, stops it at the creature that runs it, and turns into its output", async () => {
    const chat = chatWith()
    const { wrapper } = mountInSession(JobPage, { props: { payload: { id: "bash_1" } }, chat })
    expect(wrapper.find("[data-test='job-given']").text()).toBe("pytest -q")
    expect([has(wrapper, "job-pending"), has(wrapper, "job-output")]).toEqual([true, false])
    await tap(wrapper, "job-stop")
    await flushPromises()
    expect(terrariumAPI.stopCreatureTask).toHaveBeenCalledWith("g1", "worker", "bash_1")
    expect(wrapper.find("[data-test='job-stop']").attributes("disabled")).toBeDefined()

    delete chat.runningJobs.bash_1
    Object.assign(chat.messagesByTab.worker[0].parts[0], {
      status: "interrupted",
      result: "2 passed\n",
    })
    await flushPromises()
    expect(wrapper.find("[data-test='job-output']").text()).toBe("2 passed")
    expect(has(wrapper, "job-stop")).toBe(false)
  })

  it("says what a call waits for instead of calling it at work", () => {
    const chat = chatWith()
    chat.runningJobs.bash_1.waitingFor = { name: "python", about: "" }
    const { wrapper } = mountInSession(JobPage, { props: { payload: { id: "bash_1" } }, chat })
    expect(wrapper.text()).toContain("waiting for python")
    expect(wrapper.text().match(/waiting for/g)).toHaveLength(1)
  })

  it("says why a job could not be stopped, and lets one try again", async () => {
    terrariumAPI.stopCreatureTask.mockRejectedValueOnce({
      response: { data: { detail: "already completed" } },
    })
    const { wrapper } = mountInSession(JobPage, {
      props: { payload: { id: "bash_1" } },
      chat: chatWith(),
    })
    await tap(wrapper, "job-stop")
    await flushPromises()
    expect(wrapper.find("[role='alert']").text()).toContain("already completed")
    expect(wrapper.find("[data-test='job-stop']").attributes("disabled")).toBeUndefined()
  })

  it("leads to the conversation it belongs to", async () => {
    const { wrapper, ctx, chat } = mountInSession(JobPage, {
      props: { payload: { id: "bash_1" } },
      chat: chatWith(),
    })
    ctx.openSide("job", { id: "bash_1" })
    await tap(wrapper, "job-chat")
    expect(chat.activeTab).toBe("worker")
    expect(ctx.layers.value).toEqual([])
  })

  it("shows a sub-agent's own conversation", async () => {
    const chat = chatWith({
      runningJobs: { agent_1: { name: "explore", type: "subagent", tab: "root", startedAt: 1 } },
    })
    const { wrapper } = mountInSession(JobPage, { props: { payload: { id: "agent_1" } }, chat })
    await flushPromises()
    expect(terrariumAPI.getSubagentConversation).toHaveBeenCalledWith("g1", "root", {
      jobId: "agent_1",
      name: "explore",
    })
    expect(wrapper.text()).toContain("find the callers")
    expect([has(wrapper, "job-stop"), has(wrapper, "job-error")]).toEqual([true, false])
    delete chat.runningJobs.agent_1
    chat.messagesByTab.root = [
      {
        role: "assistant",
        parts: [
          {
            ...bash,
            kind: "subagent",
            name: "explore",
            jobId: "agent_1",
            status: "error",
            result: "Out of turns",
          },
        ],
      },
    ]
    await flushPromises()
    expect(wrapper.find("[data-test='job-error']").text()).toBe("Out of turns")
    expect(wrapper.text()).toContain("find the callers")
  })
})

describe("JobsList", () => {
  it("opens a job, and says that a conversation nobody opened is missing", async () => {
    const chat = chatWith()
    const { wrapper, ctx } = mountInSession(JobsList, { chat })
    expect(has(wrapper, "jobs-unread")).toBe(false)
    await tap(wrapper, "job-bash_1")
    expect(ctx.side.value).toEqual({ kind: "job", payload: { id: "bash_1" } })
    delete chat.messagesByTab.root
    await flushPromises()
    expect(has(wrapper, "jobs-unread")).toBe(true)
  })
})
