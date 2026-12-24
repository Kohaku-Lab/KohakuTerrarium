import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import AskTextRenderer from "./AskTextRenderer.vue"
import CardRenderer from "./CardRenderer.vue"
import ConfirmRenderer from "./ConfirmRenderer.vue"
import SelectionRenderer from "./SelectionRenderer.vue"
import { widgetFromLegacyMessage } from "@/features/chat/widgets/widgetModel"
import { useChatStore } from "@/features/chat/store/chat"
import { useLocaleStore } from "@/platform/i18n/locale"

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

it("names the machine of an approval from another one, and only then", () => {
  const machine = (at) => {
    const widget = widgetFromLegacyMessage({ payload: { options: OPTIONS } }, "", at)
    const card = mount(ConfirmRenderer, { props: { widget, host: { send: vi.fn() } } })
    return card.find('[data-test="confirm-machine"]')
  }
  expect(machine("gpu-box").text()).toBe("gpu-box")
  expect(machine("").exists()).toBe(false)
})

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

describe("a tool approval in another language", () => {
  const four = ["allow_once", "allow_session", "deny", "never_ask"].map((id) => ({
    id,
    label: `english ${id}`,
  }))
  const spec = { tool: "write", prompt: "Allow tool: write?", options: four }
  beforeEach(() => (useLocaleStore().locale = "zh-TW"))

  it("asks and answers in it", async () => {
    const w = show(spec)
    expect(w.get('[data-test="confirm-prompt"]').text()).toBe("允許工具 write？")
    expect(w.findAll("button").map((b) => b.text())).toEqual([
      "允許一次",
      "這個工作階段都允許 write",
      "拒絕",
      "全部允許，之後不再問",
    ])
    const answered = show(spec, { replied: true, repliedActionId: "deny" })
    expect(answered.get('[data-test="ui-event-answer"]').text()).toBe("→ 拒絕")
  })

  it("names the sub-agent, whose permission ends with its run", () => {
    const w = show({ ...spec, subagent: "explore" })
    expect(w.get('[data-test="confirm-prompt"]').text()).toContain("子代理 explore")
    expect(w.findAll("button")[1].text()).toBe("這次執行都允許 write")
  })

  it("leaves every other question as it came", () => {
    const w = show({ prompt: "Ship it?", options: [{ id: "deny", label: "Not yet" }] })
    expect(w.get('[data-test="confirm-prompt"]').text()).toBe("Ship it?")
    expect(w.get("button").text()).toBe("Not yet")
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

describe("a text typed for a question", () => {
  const card = (id, resolution = {}) =>
    mount(AskTextRenderer, { props: { widget: { id, spec: {}, resolution }, host: { send() {} } } })
  const unsent = (w) => w.find('[data-test="ui-event-unsent"]')

  it.each([{ cancelled: true }, { timedOut: true }, { superseded: true }])(
    "stays to be read when the question ended without it (%#)",
    async (ending) => {
      const id = JSON.stringify(ending)
      await card(id).get("input").setValue("use the eu-west bucket")
      // The conversation is drawn anew when it is back.
      expect(card(id).get("input").element.value).toBe("use the eu-west bucket")
      expect(unsent(card(id, ending)).text()).toContain("use the eu-west bucket")
      expect(unsent(card("another", ending)).exists()).toBe(false)
    },
  )

  it("is not called unsent once it was given, or given up", async () => {
    await card("q").get("input").setValue("yes")
    const given = card("q", {
      replied: true,
      repliedActionId: "submit",
      repliedValues: { text: "yes" },
    })
    expect(unsent(given).exists()).toBe(false)
    expect(unsent(card("q", { replied: true, repliedActionId: "cancel" })).exists()).toBe(false)
  })

  it("stands below the answer that was given on another screen", async () => {
    await card("both").get("input").setValue("mine")
    const theirs = { repliedActionId: "submit", repliedValues: { text: "theirs" } }
    const ended = card("both", { superseded: true, ...theirs })
    expect(ended.get('[data-test="ui-event-answer"]').text()).toBe("→ theirs")
    expect(unsent(ended).text()).toContain("mine")
  })

  /** The card as the page draws it after it was loaded anew. */
  async function reloaded(id, resolution = {}) {
    vi.resetModules()
    const { default: Fresh } = await import("./AskTextRenderer.vue")
    return mount(Fresh, { props: { widget: { id, spec: {}, resolution }, host: { send() {} } } })
  }

  it("is there again after a reload, until the server has the answer", async () => {
    await card("ask_1").get("input").setValue("use eu-west")
    await card("ask_2").get("input").setValue("no idea")
    expect((await reloaded("ask_1")).get("input").element.value).toBe("use eu-west")
    expect(unsent(await reloaded("ask_1", { timedOut: true })).text()).toContain("use eu-west")

    const chat = useChatStore()
    chat.messagesByTab = { main: [] }
    chat._onMessage({ type: "ask_text", source: "main", event_id: "ask_1", interactive: true })
    const answer = { type: "ui_reply_ack", source: "main", event_id: "ask_1" }
    chat._onMessage({ ...answer, status: "unknown" })
    expect((await reloaded("ask_1")).get("input").element.value).toBe("use eu-west")
    chat._onMessage({ ...answer, status: "accepted" })
    expect((await reloaded("ask_1")).get("input").element.value).toBe("")
    expect((await reloaded("ask_2")).get("input").element.value).toBe("no idea")
  })

  it("does not fill the device with what nobody asks about any more", async () => {
    for (let i = 0; i < 60; i++) await card(`old_${i}`).get("input").setValue(`text ${i}`)
    expect((await reloaded("old_0")).get("input").element.value).toBe("")
    expect((await reloaded("old_59")).get("input").element.value).toBe("text 59")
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
