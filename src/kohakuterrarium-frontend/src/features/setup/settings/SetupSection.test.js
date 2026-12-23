import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { ownerView, said } from "@/features/setup/testing"

const api = vi.hoisted(() => ({
  view: vi.fn(),
  withdraw: vi.fn(async () => {}),
  approvals: vi.fn(async () => {}),
  tutorialStep: vi.fn(async () => {}),
}))
const confirm = vi.hoisted(() => vi.fn(async () => {}))
const lessons = vi.hoisted(() => vi.fn(async () => {}))
vi.mock("@/features/setup/setupApi", () => ({ setupAPI: api }))
vi.mock("element-plus", () => ({ ElMessageBox: { confirm } }))
vi.mock("@/features/setup/sessions", () => ({
  openTutorial: lessons,
  errorOf: (error) => error.message,
}))
vi.mock("@/features/setup/screen/SetupScreen.vue", () => ({
  default: { props: ["again"], template: "<div data-test='setup-screen' />" },
}))

import SetupSection from "./SetupSection.vue"
import { end, point } from "@/features/pointing/pointing"
import { connectModel, connecting, setup } from "@/features/setup/state"

const view = (extra = {}) =>
  ownerView({ needed: false, fresh: false, connected: true, model: "m/x", ...extra })
const at = (section, name) => section.find(`[data-test="${name}"]`)

async function open(first) {
  api.view.mockResolvedValue(first)
  const section = mount(SetupSection)
  await flushPromises()
  return section
}
async function click(section, name, after) {
  if (after) api.view.mockResolvedValue(after)
  await at(section, name).trigger("click")
  await flushPromises()
}

beforeEach(() => {
  setActivePinia(createPinia())
  vi.clearAllMocks()
  Object.assign(setup, { view: null, failed: false })
})

describe("SetupSection", () => {
  it("switches the questions off for everything at once, and on again", async () => {
    const section = await open(view())
    const free = { ...view().approvals, chosen: "free" }
    await click(section, "setup-choose-free", view({ approvals: free }))
    expect(api.approvals).toHaveBeenCalledWith("free")
    expect(at(section, "setup-asks-free").exists()).toBe(true)
    await click(section, "setup-choose-ask", view())
    expect(api.approvals).toHaveBeenLastCalledWith("ask")
    expect(at(section, "setup-asks-ask").exists()).toBe(true)
  })

  it("opens on the ways to connect a model when that was asked for elsewhere", async () => {
    connectModel()
    const section = await open(view({ connected: false, model: "" }))
    expect(at(section, "setup-screen").exists()).toBe(true)
    await click(section, "setup-section-back")
    expect(section.text()).not.toContain("Creature: general")
    // so does a guide that points at something there
    point([{ control: "setup.way:codex", text: "Here", done: "click" }])
    await flushPromises()
    expect(at(section, "setup-screen").exists()).toBe(true)
    end()
    section.unmount()
    expect(connecting.value).toBe(false)
  })

  it("stops using the login of another application", async () => {
    const logins = [
      { source: "codex-cli", title: said("ChatGPT login"), path: "~/.codex/auth.json" },
    ]
    const section = await open(view({ logins }))
    expect(section.text()).toMatch(
      /~\/\.codex\/auth\.json · .*setup\.loginKept|KT keeps this login fresh/,
    )
    await click(section, "setup-withdraw-codex-cli", view())
    expect(api.withdraw).toHaveBeenCalledWith("codex-cli")
    expect(at(section, "setup-withdraw-codex-cli").exists()).toBe(false)
  })

  it("deletes the practice folder only after the user agreed to that path", async () => {
    const section = await open(view({ practice: "/cfg/practice" }))
    confirm.mockRejectedValueOnce("cancel")
    await click(section, "setup-remove-practice")
    expect(confirm.mock.calls[0][0]).toContain("/cfg/practice")
    expect(api.tutorialStep).not.toHaveBeenCalled()
    await click(section, "setup-remove-practice", view())
    expect(api.tutorialStep).toHaveBeenCalledWith("remove")
    expect(at(section, "setup-remove-practice").exists()).toBe(false)
  })

  it("sets up again, starts the tutorial and the demo, and says what failed", async () => {
    const section = await open(view())
    await click(section, "setup-again")
    expect(at(section, "setup-screen").exists()).toBe(true)
    await click(section, "setup-section-back")
    await click(section, "setup-tutorial")
    expect(lessons).toHaveBeenLastCalledWith()
    lessons.mockRejectedValueOnce(new Error("no engine"))
    await click(section, "setup-start-demo")
    expect(lessons).toHaveBeenLastCalledWith({ demo: true })
    expect(at(section, "setup-section-error").text()).toBe("no engine")
  })

  it("shows somebody who may not change it only what they are told", async () => {
    const section = await open({ audience: "guest", reason: "not_ready", needed: false, texts: {} })
    expect(at(section, "setup-screen").exists()).toBe(true)
    expect(section.findAll("button")).toEqual([])
  })
})
