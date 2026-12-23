// What the bar of a fired trigger says: its name, why a Gem woke up, or only that it fired.
import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeAll, beforeEach, expect, it } from "vitest"

import MessageRow from "./MessageRow.vue"
import { _replayEvents } from "@/features/chat/store/chat"
import { WakeWords } from "@/features/gems/diary/lazyWakeWords"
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

it("names another trigger, and says that one without a name fired", () => {
  expect(shown({ type: "trigger_fired", trigger_id: "clock" })[1]).toBe("Triggered by clock")
  expect(shown({ type: "trigger_fired" })[1]).toBe("A trigger fired")
})
