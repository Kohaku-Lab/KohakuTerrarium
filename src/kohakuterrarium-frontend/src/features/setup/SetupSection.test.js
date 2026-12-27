import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { ownerView } from "@/features/setup/testing"

const api = vi.hoisted(() => ({
  view: vi.fn(),
  tutorialStep: vi.fn(async () => {}),
}))
const confirm = vi.hoisted(() => vi.fn(async () => {}))
const lessons = vi.hoisted(() => vi.fn(async () => {}))
vi.mock("@/state/setup/setupApi", () => ({ setupAPI: api }))
vi.mock("element-plus", () => ({ ElMessageBox: { confirm } }))
vi.mock("@/features/setup/sessions", () => ({
  openTutorial: lessons,
  errorOf: (error) => error.message,
}))
vi.mock("@/features/setup/screen/SetupScreen.vue", () => ({
  default: { props: ["again"], template: "<div data-test='setup-screen' />" },
}))

import SetupSection from "./SetupSection.vue"
import { setup } from "@/state/setup/state"
import { useAuthStore } from "@/platform/hosts/auth"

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

  it("starts the tutorial and the demo, and says what failed", async () => {
    const section = await open(view())
    await click(section, "setup-tutorial")
    expect(lessons).toHaveBeenLastCalledWith()
    lessons.mockRejectedValueOnce(new Error("no engine"))
    await click(section, "setup-start-demo")
    expect(lessons).toHaveBeenLastCalledWith({ demo: true })
    expect(at(section, "setup-section-error").text()).toBe("no engine")
  })

  it("shows somebody who may not change it what they are told, and their own lessons", async () => {
    useAuthStore().capabilitiesByHost = { _same_origin: { multi_user: { enabled: true } } }
    const section = await open({ audience: "guest", reason: "not_ready", needed: false, texts: {} })
    expect(at(section, "setup-screen").exists()).toBe(true)
    const offered = section.findAll("button").map((one) => one.attributes("data-test"))
    expect(offered).toContain("setup-lesson-graph")
    // Neither the tutorial, nor a lesson about what only an administrator changes.
    expect(offered.filter((one) => !one.startsWith("setup-lesson-"))).toEqual([])
    expect(offered).not.toContain("setup-lesson-machines")
  })
})
