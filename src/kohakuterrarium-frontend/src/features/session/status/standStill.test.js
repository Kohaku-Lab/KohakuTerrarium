/** The lists of running work while a hand is on them: a Stop ends only what it stood beside. */

import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/platform/api/api", () => ({
  terrariumAPI: {
    stopCreatureTask: vi.fn().mockResolvedValue({}),
    listLeftRunning: vi.fn().mockResolvedValue([]),
    endLeftRunning: vi.fn().mockResolvedValue({}),
  },
  sessionAPI: {},
  settingsAPI: { getUIPrefs: vi.fn(), updateUIPrefs: vi.fn() },
}))

import JobsTable from "./JobsTable.vue"
import JobsWidget from "@/features/session/dock/widgets/JobsWidget.vue"
import { mountInSession, phoneChat } from "@/features/session/testing/phoneHost"
import JobsList from "@/features/session/touch/work/JobsList.vue"
import { terrariumAPI } from "@/platform/api/api"

const START = new Date("2026-12-27T12:00:00")
const job = (name, second, extra = {}) => ({
  name,
  type: "tool",
  tab: "worker",
  startedAt: START.getTime() - 60_000 + second * 1000,
  ...extra,
})
const program = (id) => ({
  id,
  node: "_host",
  tool: "bash",
  command: `serve ${id}`,
  creature: "worker",
  here: true,
  open: true,
  since: START.getTime() / 1000 - 60,
})

beforeEach(() => {
  vi.useFakeTimers({ now: START })
  setActivePinia(createPinia())
  vi.clearAllMocks()
  terrariumAPI.listLeftRunning.mockResolvedValue([])
})
afterEach(() => vi.useRealTimers())

async function open(list, { left = [] } = {}) {
  terrariumAPI.listLeftRunning.mockResolvedValue(left)
  const chat = phoneChat({
    runningJobs: { a: job("build", 1), b: job("test", 2) },
    getJobElapsed: () => "58s",
  })
  const { wrapper } = mountInSession(list, { chat })
  await flushPromises()
  await vi.advanceTimersByTimeAsync(1000)
  const row = (id) => wrapper.find(`[data-test$='job-${id}']`)
  return {
    chat,
    wrapper,
    row,
    rows: () =>
      wrapper
        .findAll("[data-test*='job-']")
        .map((one) => one.attributes("data-test").split("job-")[1]),
    stop: (id) => row(id).findAll("button").at(-1).trigger("click"),
    root: wrapper.find("div, section"),
    stopped: () => terrariumAPI.stopCreatureTask.mock.calls.map((call) => call[2]),
  }
}

describe.each([
  ["the window of the dock", JobsWidget],
  ["the Status tab", JobsTable],
])("%s", (_name, list) => {
  it("keeps every row in its place while the pointer is on it", async () => {
    const { chat, row, rows, root, stop, stopped } = await open(list)
    expect(rows()).toEqual(["b", "a"])
    await root.trigger("pointerenter", { pointerType: "mouse" })
    chat.runningJobs.c = job("lint", 3)
    delete chat.runningJobs.b
    await flushPromises()
    expect(rows()).toEqual(["b", "a", "c"])
    expect(row("b").text()).toMatch(/Finished$/)
    await stop("b")
    expect(stopped()).toEqual([])
    await stop("a")
    expect(stopped()).toEqual(["a"])

    await root.trigger("pointerleave")
    expect(rows()).toEqual(["c", "a"])
    await stop("c")
    expect(stopped(), "it has just come to where another stood").toEqual(["a"])
    await vi.advanceTimersByTimeAsync(1000)
    await stop("c")
    expect(stopped()).toEqual(["a", "c"])
  })

  it("lets new work wait while programs stand below it, and keeps those too", async () => {
    const { chat, wrapper, rows, root } = await open(list, {
      left: [program("one"), program("two")],
    })
    const programs = () => wrapper.findAll("[data-test^='left-end-']").map((one) => one.text())
    await root.trigger("pointerenter", { pointerType: "mouse" })
    chat.runningJobs.c = job("lint", 3)
    terrariumAPI.listLeftRunning.mockResolvedValue([program("two")])
    await vi.advanceTimersByTimeAsync(5000)
    expect(rows()).toEqual(["b", "a"])
    expect(programs()).toEqual(["Finished", "Stop"])
    await wrapper.find("[data-test='left-end-one']").trigger("click")
    expect(terrariumAPI.endLeftRunning).not.toHaveBeenCalled()
    await root.trigger("pointerleave")
    expect(rows()).toEqual(["c", "b", "a"])
    expect(programs()).toEqual(["Stop"])
  })
})

it("a line on what a job waits for pushes no row under the pointer, and its Stop ends no later job", async () => {
  const { chat, wrapper, root, stopped } = await open(JobsWidget)
  const line = () => wrapper.find("[data-testid='tool-waiting']")
  const held = () => wrapper.find("[data-testid='tool-waiting-stop']").trigger("click")
  chat.stopTask = vi.fn()
  await root.trigger("pointerenter", { pointerType: "mouse" })
  chat.runningJobs.b.waitingFor = { id: "a", name: "build" }
  await flushPromises()
  expect(line().exists()).toBe(false)
  await root.trigger("pointerleave")
  expect(line().text()).toContain("build")
  await root.trigger("pointerenter", { pointerType: "mouse" })
  chat.runningJobs.b.waitingFor = null
  await flushPromises()
  expect(line().classes()).toContain("invisible")

  chat.runningJobs.c = job("lint", 3)
  chat.runningJobs.b.waitingFor = { id: "c", name: "lint" }
  await flushPromises()
  await held()
  expect(chat.stopTask).not.toHaveBeenCalled()
  await vi.advanceTimersByTimeAsync(1000)
  await held()
  expect(chat.stopTask).toHaveBeenCalledWith("c")
  expect(stopped()).toEqual([])
})

it("on a phone the rows stay under a finger and shortly after it", async () => {
  const { chat, rows, root, wrapper } = await open(JobsList)
  await root.trigger("touchstart")
  await root.trigger("touchend")
  chat.runningJobs.c = job("lint", 3)
  delete chat.runningJobs.b
  chat.messagesByTab = {
    worker: [
      {
        role: "assistant",
        parts: [{ type: "tool", kind: "subagent", name: "test", jobId: "b", status: "done" }],
      },
    ],
  }
  await flushPromises()
  expect(rows()).toEqual(["b", "a", "c"])
  expect(wrapper.find("h3").text()).toBe("Running 2")
  await vi.advanceTimersByTimeAsync(3000)
  expect(rows()).toEqual(["c", "a", "b"])
})
