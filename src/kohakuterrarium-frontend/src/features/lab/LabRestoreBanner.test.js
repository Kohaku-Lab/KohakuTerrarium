import { flushPromises, mount } from "@vue/test-utils"
import { beforeEach, describe, expect, it, vi } from "vitest"

const api = vi.hoisted(() => ({
  getRestoreState: vi.fn(),
  retryRestore: vi.fn(),
  dismissRestore: vi.fn(),
}))
const message = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn() }))
vi.mock("@/platform/api/api", () => ({ sessionAPI: api }))
vi.mock("@/platform/i18n/i18n", () => ({
  useI18n: () => ({ t: (k, p) => (p ? `${k}:${JSON.stringify(p)}` : k), locale: { value: "en" } }),
}))
vi.mock("element-plus", () => ({ ElMessage: message }))
const feed = vi.hoisted(() => ({ tell: {} }))
vi.mock("@/platform/ws/serverChanges/feed", () => ({
  watchKind: (kind, subscriber) => {
    feed.tell[kind] = subscriber
    return () => delete feed.tell[kind]
  },
}))

import LabRestoreBanner from "./LabRestoreBanner.vue"

const failedRow = {
  path: "/s/beta.kohakutr",
  session_id: "beta",
  title: "March receipts",
  failed: "pwd missing",
  restored_this_boot: false,
}
const okRow = {
  path: "/s/alpha.kohakutr",
  session_id: "alpha",
  failed: null,
  restored_this_boot: true,
}

beforeEach(() => {
  vi.clearAllMocks()
  vi.useRealTimers()
})

describe("LabRestoreBanner", () => {
  it("shows nothing when every session came back", async () => {
    api.getRestoreState.mockResolvedValue({ running: false, rows: [okRow] })
    const w = mount(LabRestoreBanner)
    await flushPromises()
    expect(w.find("[data-test='lab-restore']").exists()).toBe(false)
    expect(w.emitted("restored")).toHaveLength(1)
  })

  it("polls while restoring, then lists failures", async () => {
    vi.useFakeTimers()
    api.getRestoreState
      .mockResolvedValueOnce({
        running: true,
        rows: [
          { ...okRow, restored_this_boot: false },
          { ...failedRow, failed: null },
        ],
      })
      .mockResolvedValueOnce({ running: false, rows: [okRow, failedRow] })
    const w = mount(LabRestoreBanner)
    await flushPromises()
    expect(w.text()).toContain('lab.restore.restoring:{"n":2}')
    expect(w.emitted("restored")).toBeUndefined()
    await vi.advanceTimersByTimeAsync(2000)
    await flushPromises()
    expect(w.text()).toContain('lab.restore.failed:{"n":1}')
    expect(w.find("[data-test='lab-restore-beta']").text()).toContain("pwd missing")
    expect(w.find("[data-test='lab-restore-beta']").text()).toContain("March receipts")
    expect(w.emitted("restored")).toHaveLength(1)
  })

  it("follows sessions of other machines that fail to come back while it is open", async () => {
    api.getRestoreState.mockResolvedValueOnce({ running: false, rows: [] })
    const w = mount(LabRestoreBanner)
    await flushPromises()
    expect(w.text()).toBe("")
    const far = { ...failedRow, names: ["ada"], node_id: "desk" }
    api.getRestoreState.mockResolvedValueOnce({
      running: false,
      rows: [{ ...far, again_at: new Date().setHours(14, 2) / 1000 }],
    })
    feed.tell.returns.changed()
    await flushPromises()
    expect(w.text()).toContain("ada · desk")
    expect(w.find("[data-test='return-again']").text()).toContain("2:02")
    api.getRestoreState.mockResolvedValueOnce({ running: false, rows: [far] })
    feed.tell.returns.changed()
    await flushPromises()
    expect(w.find("[data-test='return-again']").exists()).toBe(false)
    expect(w.find("[data-test='lab-restore-retry']").exists()).toBe(true)
  })

  it("says nothing of zero sessions while the server has not finished", async () => {
    api.getRestoreState.mockResolvedValue({ running: true, rows: [okRow, failedRow] })
    const w = mount(LabRestoreBanner)
    await flushPromises()
    expect(w.text()).toBe("")
    w.unmount()
  })

  it("lists jobs the restart killed until dismissed in this browser", async () => {
    const storage = new Map()
    vi.stubGlobal("localStorage", {
      getItem: (k) => storage.get(k) ?? null,
      setItem: (k, v) => storage.set(k, String(v)),
    })
    const outcome = {
      status: "restored",
      session_id: "g1",
      killed: {
        epsilon: [
          { job_id: "bash_1", kind: "tool", name: "bash" },
          { job_id: "sa_1", kind: "subagent", name: "explore" },
        ],
      },
    }
    api.getRestoreState.mockResolvedValue({ running: false, rows: [okRow], outcomes: [outcome] })
    const w = mount(LabRestoreBanner)
    await flushPromises()
    const block = w.find("[data-test='lab-restore-killed']")
    expect(block.text()).toContain('lab.restore.killed:{"n":2}')
    expect(block.text()).toContain("epsilon: bash, explore (sub-agent)")
    expect(w.text()).not.toContain("lab.restore.failed")
    await w.find("[data-test='lab-restore-killed-dismiss']").trigger("click")
    expect(w.find("[data-test='lab-restore']").exists()).toBe(false)
    expect(storage.get("kt.lab.killedJobsSeen")).toBe("bash_1,sa_1")
    const again = mount(LabRestoreBanner)
    await flushPromises()
    expect(again.find("[data-test='lab-restore']").exists()).toBe(false)
    vi.unstubAllGlobals()
  })

  it("retries and dismisses a failed session, then re-reads", async () => {
    api.getRestoreState
      .mockResolvedValueOnce({ running: false, rows: [failedRow] })
      .mockResolvedValueOnce({ running: false, rows: [failedRow] })
      .mockResolvedValue({ running: false, rows: [] })
    api.retryRestore.mockResolvedValue({ status: "failed", error: "still missing" })
    const w = mount(LabRestoreBanner)
    await flushPromises()
    await w.find("[data-test='lab-restore-retry']").trigger("click")
    await flushPromises()
    expect(api.retryRestore).toHaveBeenCalledWith("/s/beta.kohakutr")
    expect(message.error).toHaveBeenCalledWith("still missing")
    await w.find("[data-test='lab-restore-dismiss']").trigger("click")
    await flushPromises()
    expect(api.dismissRestore).toHaveBeenCalledWith("/s/beta.kohakutr")
    expect(w.find("[data-test='lab-restore']").exists()).toBe(false)
  })
})
