import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import AskTextRenderer from "./AskTextRenderer.vue"
import CardRenderer from "./CardRenderer.vue"
import ConfirmRenderer from "./ConfirmRenderer.vue"
import SelectionRenderer from "./SelectionRenderer.vue"

const OPTIONS = [
  { id: "allow_once", label: "Allow once" },
  { id: "deny", label: "Deny" },
]

function show(spec, resolution = null) {
  return mount(ConfirmRenderer, {
    props: { widget: { spec: { options: OPTIONS, ...spec }, resolution }, host: { send: vi.fn() } },
  })
}

/** Give every element the box of a detail `content` px tall in a view of `view` px. */
function layout({ content, view, top = 0 }) {
  vi.spyOn(HTMLElement.prototype, "scrollHeight", "get").mockReturnValue(content)
  vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(view)
  vi.spyOn(HTMLElement.prototype, "scrollTop", "get").mockImplementation(() => top)
  return (value) => (top = value)
}

beforeEach(() => setActivePinia(createPinia()))
afterEach(() => vi.restoreAllMocks())

describe("ConfirmRenderer detail", () => {
  it("holds the whole detail, line breaks kept", () => {
    const detail = `command: ${"x".repeat(5000)}\npath: /end`
    expect(show({ detail }).get('[data-test="confirm-detail"]').element.textContent).toBe(detail)
  })

  it("says there is more below until the end is reached", async () => {
    const scrollTo = layout({ content: 900, view: 200 })
    const w = show({ detail: "long" })
    await w.vm.$nextTick()
    expect(w.find('[data-test="confirm-detail-more"]').exists()).toBe(true)
    scrollTo(700)
    await w.get('[data-test="confirm-detail"]').trigger("scroll")
    expect(w.find('[data-test="confirm-detail-more"]').exists()).toBe(false)
  })

  it("adds no hint when all of it is in view", async () => {
    layout({ content: 100, view: 100 })
    const w = show({ detail: "short" })
    await w.vm.$nextTick()
    expect(w.find('[data-test="confirm-detail-more"]').exists()).toBe(false)
  })
})

describe("ConfirmRenderer folder and cut", () => {
  it("names the folder, and says so when the detail is only the start", () => {
    const w = show({ detail: "x", cwd: "/work/app", truncated: true })
    expect(w.get('[data-test="confirm-cwd"]').text()).toContain("/work/app")
    expect(w.find('[data-test="confirm-cut"]').exists()).toBe(true)
  })

  it("adds neither to a prompt without them", () => {
    const w = show({ detail: "x", cwd: "", truncated: false })
    expect(w.find('[data-test="confirm-cwd"]').exists()).toBe(false)
    expect(w.find('[data-test="confirm-cut"]').exists()).toBe(false)
  })
})

describe("an answered prompt", () => {
  const PICKS = [
    { id: "a", label: "Postgres" },
    { id: "b", label: "SQLite" },
  ]
  const answered = (component, spec, resolution) =>
    mount(component, {
      props: { widget: { spec, resolution: { replied: true, ...resolution } }, host: {} },
    })

  it.each([
    [ConfirmRenderer, { options: OPTIONS }, { repliedActionId: "allow_once" }, "→ Allow once"],
    [CardRenderer, { actions: OPTIONS }, { repliedActionId: "deny" }, "→ Deny"],
    [SelectionRenderer, { options: PICKS }, { repliedValues: { selected: "b" } }, "→ SQLite"],
    [
      SelectionRenderer,
      { options: PICKS, multi: true },
      { repliedValues: { selected: ["a", "b"] } },
      "→ Postgres, SQLite",
    ],
    [AskTextRenderer, {}, { repliedValues: { text: "eu-west" } }, "→ eu-west"],
  ])("shows what was picked, in the option's words (%#)", (component, spec, resolution, text) => {
    const w = answered(component, spec, resolution)
    expect(w.get('[data-test="ui-event-answer"]').text()).toBe(text)
    expect(w.text()).not.toContain("elsewhere")
  })

  it.each([
    [{ cancelled: true }, "cancelled"],
    [{ timedOut: true }, "timed out"],
  ])("says how a question without an answer ended (%#)", (ending, text) => {
    const w = answered(ConfirmRenderer, { options: OPTIONS }, { replied: false, ...ending })
    expect(w.text()).toContain(text)
    expect(w.text()).not.toContain("elsewhere")
    expect(w.find('[data-test="ui-event-answer"]').exists()).toBe(false)
    expect(w.findAll("button").every((b) => b.element.disabled)).toBe(true)
  })

  it("shows an answer given on another screen as such, with the answer", () => {
    const w = answered(
      ConfirmRenderer,
      { options: OPTIONS },
      { replied: false, superseded: true, repliedActionId: "deny" },
    )
    expect(w.text()).toContain("answered elsewhere")
    expect(w.get('[data-test="ui-event-answer"]').text()).toBe("→ Deny")
  })
})
