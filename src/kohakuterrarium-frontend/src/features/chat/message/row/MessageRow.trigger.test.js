// What the bar of a fired trigger says: its name, why a Gem woke up, what a page sent, or only that it fired.
import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeAll, beforeEach, expect, it } from "vitest"

import MessageRow from "./MessageRow.vue"
import { _replayEvents } from "@/features/chat/store/chat"
import { WakeWords } from "@/features/chat/message/row/lazyWakeWords"
import { loadView } from "@/platform/pageVersion/lazyView"

beforeAll(() => loadView(WakeWords), 60_000)
beforeEach(() => setActivePinia(createPinia()))

function shown(event) {
  const { messages } = _replayEvents([], [{ content: "What happened: …", ...event }])
  const message = messages.find((one) => one.role === "trigger")
  const wrapper = mount(MessageRow, { props: { message, messageIdx: 0, tabId: "main" } })
  return [message, wrapper.text().replace(/\s+/g, " ").trim()]
}

const why = [
  { kind: "asked", text: "" },
  { kind: "chosen", text: "look at CI" },
]

it.each([
  { type: "activity", activity_type: "trigger_fired", trigger_id: "gem", detail: "you", why },
  {
    type: "inbound_message",
    notice: { activity: "trigger_fired", detail: "[gem] you", trigger_id: "gem", why },
  },
])("says why a Gem woke up, live and from the log", (event) => {
  const [message, text] = shown(event)
  expect(text).toBe("Woke up: You woke it, A time it chose: look at CI")
  expect(message.content).toBe("you")
})

const sent = {
  page: "Trip costs · numbers",
  content: "people: 2, note: ![x](https://x.example/x.png)",
}

it.each([
  { type: "activity:page_message", ...sent },
  {
    type: "inbound_message",
    content: "<widget_event/>",
    notice: { activity: "page_message", ...sent },
  },
])("names the page and what it sent, whose data is no Markdown", async (event) => {
  const { messages } = _replayEvents([], [event])
  const wrapper = mount(MessageRow, {
    props: { message: messages[0], messageIdx: 0, tabId: "main" },
  })
  expect(wrapper.text().trim()).toBe(sent.page)
  await wrapper.find("[role=button]").trigger("click")
  expect(wrapper.text()).toContain(sent.content)
  expect(wrapper.find("img").exists()).toBe(false)
})

it("names another trigger, and says that one without a name fired", () => {
  expect(shown({ type: "trigger_fired", trigger_id: "clock" })[1]).toBe("Triggered by clock")
  expect(shown({ type: "trigger_fired" })[1]).toBe("A trigger fired")
})

it.each([
  ["timer_builtin", "", "Triggered by timer"],
  ["timer_builtin_2", "", "Triggered by timer 2"],
  ["custom_RainTrigger_12", "", "Triggered by RainTrigger 12"],
  ["rain_builtin", "", "Triggered by rain"],
  ["custom_RainTrigger", "", "Triggered by RainTrigger"],
  ["trigger_3fa9c1de", "timer", "Triggered by timer"],
  ["trigger_3fa9c1de", "", "A trigger fired"],
  ["trigger_3fa9c1de", "schedule", "Triggered by schedule"],
  ["custom_feed", "", "Triggered by custom_feed"],
])("says what %s is, whose id nobody chose", (trigger_id, event_type, text) => {
  expect(shown({ type: "trigger_fired", trigger_id, event_type })[1]).toBe(text)
})
