import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { reactive } from "vue"

import { lessonView, ownerView, said } from "@/features/setup/testing"

const api = vi.hoisted(() => ({
  tutorial: vi.fn(),
  tutorialStep: vi.fn(),
  answered: vi.fn(async () => {}),
  view: vi.fn(async () => null),
}))
const poll = vi.hoisted(() => ({ tick: null }))
const left = vi.hoisted(() => vi.fn())
const sessions = vi.hoisted(() => ({ first: vi.fn(async () => {}), show: vi.fn(async () => {}) }))
const held = vi.hoisted(() => ({ chat: null }))
vi.mock("@/state/setup/setupApi", () => ({ setupAPI: api }))
vi.mock("@/platform/time/useVisibilityInterval", () => ({
  useVisibilityInterval: (callback) => (poll.tick = callback),
}))
vi.mock("@/state/newSession/firstMessage", () => ({ leaveFirstMessage: left }))
vi.mock("@/features/chat/store/chat", () => ({ useChatStore: () => held.chat }))
const remote = vi.hoisted(() => ({ relevant: false }))
vi.mock("@/state/remote/remoteAccess", () => ({ useRemoteAccessStore: () => remote }))
vi.mock("@/features/setup/sessions", () => ({
  openFirstSession: sessions.first,
  showPractice: sessions.show,
  errorOf: (error) => error.message,
}))

import FirstAnswer from "./FirstAnswer.vue"
import LessonBar from "./LessonBar.vue"
import FolderChoice from "@/features/files/choosing/FolderChoice.vue"
import { connecting, follow, followed, ownFolder, setup } from "@/state/setup/state"
import { useGemsStore } from "@/state/gems/gems"
import { activeSection } from "@/state/settings/settingsNav"
import { useTabsStore } from "@/state/tabs/tabs"
import { useSymbiontsStore } from "@/features/symbionts/store/symbionts"

const at = (bar, name) => bar.find(`[data-test="${name}"]`)
const todo = (extra) => ({
  session_id: "s1",
  creature: "guide",
  send: "",
  open: "",
  card: null,
  ...extra,
})

async function open(view) {
  api.tutorial.mockResolvedValue(view)
  const bar = mount(LessonBar, {
    props: { instance: { id: "s1" } },
    global: { stubs: { DirectoryPicker: true } },
  })
  await flushPromises()
  return bar
}
async function click(bar, name) {
  await at(bar, name).trigger("click")
  await flushPromises()
}

beforeEach(() => {
  setActivePinia(createPinia())
  vi.clearAllMocks()
  held.chat = reactive({ processing: false, anyProcessing: false, messagesByTab: {} })
  held.chat.openTab = vi.fn()
  setup.view = ownerView()
  follow("s1")
})

describe("LessonBar", () => {
  it("sends the message of the step, shows the card of a creature, and goes on", async () => {
    const bar = await open(lessonView())
    api.tutorialStep.mockResolvedValueOnce({
      ...lessonView({}, { step: "creature" }),
      todo: todo({ send: "What is here?" }),
    })
    await click(bar, "lesson-act")
    expect(left).toHaveBeenCalledWith("s1", { text: "What is here?" })
    held.chat.processing = true
    await flushPromises()
    api.tutorial.mockResolvedValue(lessonView({}, { step: "creature" }))
    held.chat.processing = false
    await flushPromises()

    const card = { title: "guide", lines: ["Model: x"] }
    api.tutorialStep
      .mockResolvedValueOnce({ ...lessonView(), todo: todo({ open: "creature", card }) })
      .mockResolvedValueOnce(lessonView({}, { done: true }))
    await click(bar, "lesson-act")
    expect(api.tutorialStep).toHaveBeenLastCalledWith("done", { lesson: "creature" })
    expect(at(bar, "lesson-card").text()).toContain("Model: x")
    expect(at(bar, "lesson-act").exists()).toBe(false)

    api.tutorialStep.mockResolvedValueOnce(lessonView({}, { id: "approval", number: 2 }))
    await click(bar, "lesson-next")
    expect(at(bar, "lesson-title").text()).toContain("2/5")
    expect(at(bar, "lesson-card").exists()).toBe(false)
  })

  it("sends to the guide, whatever conversation is open", async () => {
    const bar = await open(lessonView())
    const order = []
    held.chat.openTab.mockImplementation((tab) => order.push(tab))
    left.mockImplementationOnce(() => order.push("sent"))
    api.tutorialStep.mockResolvedValue({ ...lessonView(), todo: todo({ send: "Run it" }) })
    held.chat._rootSourceName = "guide"
    await click(bar, "lesson-act")
    expect(order).toEqual(["root", "sent"])
  })

  it("holds the button until the guide has finished with the step", async () => {
    const bar = await open(lessonView({}, { step: "start" }))
    api.tutorialStep.mockResolvedValueOnce({
      ...lessonView({}, { step: "start" }),
      todo: todo({ send: "Run the check" }),
    })
    await click(bar, "lesson-act")
    const waits = () => at(bar, "lesson-act").element.disabled
    expect(waits()).toBe(true)
    held.chat.processing = true
    await flushPromises()
    expect(waits()).toBe(true)
    api.tutorial.mockResolvedValue(lessonView({}, { action: said("Ask something else") }))
    held.chat.processing = false
    await flushPromises()
    expect(waits()).toBe(false)
    expect(at(bar, "lesson-act").text()).toBe("Ask something else")
  })

  it("frees the button when the message started no turn", async () => {
    vi.useFakeTimers()
    try {
      const bar = await open(lessonView())
      api.tutorialStep.mockResolvedValueOnce({ ...lessonView(), todo: todo({ send: "x" }) })
      await click(bar, "lesson-act")
      vi.advanceTimersByTime(10_000)
      await flushPromises()
      expect(at(bar, "lesson-act").element.disabled).toBe(false)
    } finally {
      vi.useRealTimers()
    }
  })

  it("moves to the session that came back", async () => {
    const bar = await open(lessonView({}, { id: "session", step: "session", last: true }))
    api.tutorialStep.mockResolvedValueOnce({ ...lessonView(), todo: todo({ session_id: "s2" }) })
    const pressed = click(bar, "lesson-act")
    expect(followed.value).toEqual({ id: "s1", kind: "lesson", returning: true })
    await pressed
    expect(followed.value.returning).toBe(false)
    expect(sessions.show).toHaveBeenCalledWith("s2", "s1")
  })

  it("lets the user go on without doing the step, but not press it while the guide works", async () => {
    held.chat.processing = true
    const bar = await open(lessonView())
    expect(at(bar, "lesson-act").element.disabled).toBe(true)
    expect(at(bar, "lesson-next").element.disabled).toBe(false)

    // While the guide waits for an answer in the chat, the button does not look busy.
    const spins = () => at(bar, "lesson-act").find(".animate-spin").exists()
    expect(spins()).toBe(true)
    const question = { role: "ui_event", uiEventType: "confirm", interactive: true }
    held.chat.messagesByTab = { guide: [question] }
    await flushPromises()
    expect(spins()).toBe(false)
    held.chat.messagesByTab = { guide: [{ ...question, replied: true }] }
    await flushPromises()
    expect(spins()).toBe(true)
  })

  it("does not fall back to an answer that is older than the last step", async () => {
    const bar = await open(lessonView())
    let late
    api.tutorial.mockReturnValueOnce(new Promise((resolve) => (late = resolve)))
    poll.tick()
    api.tutorialStep.mockResolvedValueOnce(lessonView({}, { id: "approval", number: 2 }))
    await click(bar, "lesson-next")
    late(lessonView())
    await flushPromises()
    expect(at(bar, "lesson-title").text()).toContain("2/5")
  })

  it("says after the last lesson where to go, depending on whether a model is there", async () => {
    const bar = await open(lessonView({ lesson: null }))
    await click(bar, "lesson-after-own_folder")
    expect(sessions.first).not.toHaveBeenCalled()
    expect([connecting.value, activeSection.value]).toEqual([true, "providers"])
    expect(ownFolder.value).toBe(true)
    expect(at(bar, "lesson-after-phone").exists()).toBe(false)
    remote.relevant = true
    const atComputer = await open(lessonView({ lesson: null }))
    await click(atComputer, "lesson-after-phone")
    expect(activeSection.value).toBe("remote")
    setup.view = ownerView({ connected: true })
    const real = await open(lessonView({ lesson: null, demo: false }))
    await click(real, "lesson-after-own_folder")
    expect(sessions.first).not.toHaveBeenCalled()
    real.findComponent(FolderChoice).vm.$emit("pick", "/home/me/shop")
    await flushPromises()
    expect(sessions.first).toHaveBeenCalledWith("", "/home/me/shop")
    await click(real, "lesson-close")
    expect(followed.value).toBe(null)
  })

  it("names pearls, Gems and outside agents, and opens the way to the last two", async () => {
    const bar = await open(lessonView({ lesson: null }))
    const named = () => bar.findAll('[data-test^="lesson-way-"]').map((card) => card.text())
    expect(named()).toHaveLength(6)
    expect(at(bar, "lesson-way-canvas").text()).toContain("pearl")
    expect(at(bar, "lesson-after-canvas").exists()).toBe(false)
    await click(bar, "lesson-after-gems")
    await click(bar, "lesson-after-agents")
    expect(Object.keys(useTabsStore().byId)).toEqual(expect.arrayContaining(["gem", "symbiont"]))
    useGemsStore().missing = true
    useSymbiontsStore().missing = true
    await flushPromises()
    // Without a manager an agent can still work in a team or come into a session.
    expect(named()).toHaveLength(5)
    expect(at(bar, "lesson-after-agents").exists()).toBe(true)
    expect(at(bar, "lesson-way-gems").exists()).toBe(false)
  })

  it("shows what went wrong and stays usable", async () => {
    const bar = await open(lessonView())
    api.tutorialStep.mockRejectedValueOnce(new Error("The practice session is not running"))
    await click(bar, "lesson-act")
    expect(at(bar, "lesson-error").text()).toContain("not running")
    api.tutorialStep.mockResolvedValueOnce(lessonView())
    await click(bar, "lesson-leave")
    expect(api.tutorialStep).toHaveBeenLastCalledWith("leave", undefined)
    expect(followed.value).toBe(null)
  })

  it("carries the demo mark while the demo plays, and none with a model", async () => {
    expect(at(await open(lessonView()), "lesson-demo").text()).toContain("written beforehand")
    const real = lessonView({ demo: false, demo_text: null })
    expect(at(await open(real), "lesson-demo").exists()).toBe(false)
  })
})

describe("FirstAnswer", () => {
  it("ends the first run with the first text of a creature, not with a call or a running turn", async () => {
    follow("s1", "first")
    held.chat.messagesByTab = { root: [{ role: "user", content: "hi" }] }
    mount(FirstAnswer)
    held.chat.anyProcessing = true
    held.chat.messagesByTab.root.push({ role: "assistant", parts: [{ type: "tool", name: "x" }] })
    await flushPromises()
    held.chat.anyProcessing = false
    await flushPromises()
    expect(api.answered).not.toHaveBeenCalled()
    held.chat.messagesByTab.root[1].parts.push({ type: "text", content: "Hello" })
    await flushPromises()
    expect(api.answered).toHaveBeenCalledTimes(1)
    expect(followed.value).toBe(null)
  })

  it("asks again the next time when the host was away", async () => {
    follow("s1", "first")
    api.answered.mockRejectedValueOnce(new Error("offline"))
    held.chat.messagesByTab = { root: [{ role: "assistant", content: said("x").text }] }
    mount(FirstAnswer)
    await flushPromises()
    expect(followed.value).toEqual({ id: "s1", kind: "first" })
  })
})
