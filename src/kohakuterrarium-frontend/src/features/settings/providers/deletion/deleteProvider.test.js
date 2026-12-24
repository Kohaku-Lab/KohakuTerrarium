import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

const api = vi.hoisted(() => ({ getProfiles: vi.fn(), deleteBackend: vi.fn() }))
const messages = vi.hoisted(() => ({ show: vi.fn(), confirm: vi.fn() }))
vi.mock("@/platform/api/api", () => ({ settingsAPI: api }))
vi.mock("element-plus", () => {
  const ElMessage = {
    success: (message) => messages.show({ type: "success", message }),
    error: (message) => messages.show({ type: "error", message }),
  }
  const ElNotification = (options) => messages.show(options)
  return { ElMessage, ElNotification, ElMessageBox: { confirm: messages.confirm } }
})

import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/settingsTexts"
import { deleteProvider } from "./deleteProvider"

const PROFILES = [
  { provider: "acme", name: "fast" },
  { provider: "acme", name: "big" },
  { provider: "other", name: "fast" },
]
const box = (question) => question.find("[data-test='delete-presets']")

/** Delete `acme`, whose question is answered by `answer` once it shows its presets. */
async function ask(profiles, answer = () => {}, ...options) {
  if (profiles) api.getProfiles.mockResolvedValueOnce({ profiles })
  else api.getProfiles.mockRejectedValueOnce(new Error("offline"))
  messages.confirm.mockImplementationOnce(async (message) => {
    const question = mount({ render: () => message })
    expect(question.text()).toContain('Delete the provider "acme"?')
    await flushPromises()
    await answer(question)
    question.unmount()
  })
  return deleteProvider(useI18n().t, "acme", ...options)
}

/** What was said last: its kind, its lines and how long it stays. */
function said() {
  const { type, title, message, duration } = messages.show.mock.lastCall[0]
  if (typeof message === "string") return { type, lines: [message], duration }
  const shown = mount({ render: () => message })
  return { type, lines: [title, ...shown.findAll("p").map((p) => p.text())], duration }
}

beforeEach(() => {
  setActivePinia(createPinia())
  vi.clearAllMocks()
  api.deleteBackend.mockResolvedValue({ presets: [], kept_presets: [], without_model: [] })
})

describe("deleting a provider", () => {
  it("names its presets and keeps them unless the box is ticked", async () => {
    api.deleteBackend.mockResolvedValueOnce({
      presets: [],
      kept_presets: ["acme/fast", "acme/big"],
      without_model: [{ kind: "subagent", name: "explore", model: "acme/big" }],
    })
    const done = await ask(PROFILES, (question) => {
      expect(box(question).text()).toContain("Also delete its presets (2)")
      expect(
        box(question)
          .findAll("li")
          .map((li) => li.text()),
      ).toEqual(["fast", "big"])
      expect(box(question).find("input").element.checked).toBe(false)
    })
    expect(done).toBe(true)
    expect(api.deleteBackend).toHaveBeenCalledExactlyOnceWith("acme", { presets: false })
    expect(said()).toEqual({
      type: "warning",
      duration: 0,
      lines: [
        "Deleted provider: acme",
        "Presets without a provider now: acme/fast, acme/big",
        "Without a working model now, choose another one for:",
        "· Sub-agent explore (acme/big)",
      ],
    })
  })

  it("deletes them when it is, and says what still needs a model and what does not", async () => {
    api.deleteBackend.mockResolvedValueOnce({
      presets: ["acme/fast"],
      kept_presets: [],
      without_model: [
        { kind: "default", name: "", model: "acme/fast" },
        { kind: "subagent", name: "explore", model: "acme/fast" },
        { kind: "gem", name: "Amber", model: "acme/fast" },
      ],
    })
    await ask(PROFILES, (question) => box(question).find("input").setValue(true))
    expect(api.deleteBackend).toHaveBeenLastCalledWith("acme", { presets: true })
    expect(said().lines).toEqual([
      "Deleted provider: acme",
      "Deleted presets: acme/fast",
      "Without a working model now, choose another one for:",
      "· Default model (acme/fast)",
      "· Gems Amber (acme/fast)",
      "These use the model of their creature again:",
      "· Sub-agent explore (acme/fast)",
    ])
    await ask(PROFILES)
    expect(api.deleteBackend).toHaveBeenLastCalledWith("acme", { presets: false })
  })

  it("has a line for every kind of setting the server names", async () => {
    const kinds = ["default", "subagent", "child", "summary", "gem", "plugin", "tool"]
    api.deleteBackend.mockResolvedValueOnce({
      without_model: kinds.map((kind) => ({ kind, name: "x", model: "acme/m" })),
    })
    await ask([])
    const { lines } = said()
    expect(lines.filter((line) => line.startsWith("· "))).toHaveLength(kinds.length)
    expect(lines.join()).not.toContain("deleteProvider.")
  })

  it("shows no box without presets or when they cannot be read", async () => {
    for (const profiles of [[PROFILES[2]], null])
      await ask(profiles, (question) => expect(box(question).exists()).toBe(false))
    expect(api.deleteBackend).toHaveBeenCalledTimes(2)
    expect(said()).toMatchObject({ type: "success", lines: ["Deleted provider: acme"] })
  })

  it("deletes nothing when the question is closed or its page is gone, and tells a failure", async () => {
    expect(await ask(PROFILES, () => Promise.reject(new Error("cancel")))).toBe(false)
    expect(await ask(PROFILES, undefined, () => false)).toBe(false)
    expect(api.deleteBackend).not.toHaveBeenCalled()
    api.deleteBackend.mockRejectedValueOnce({ response: { data: { detail: "built-in" } } })
    expect(await ask([])).toBe(false)
    expect(said()).toMatchObject({ type: "error", lines: ["built-in"] })
  })
})
