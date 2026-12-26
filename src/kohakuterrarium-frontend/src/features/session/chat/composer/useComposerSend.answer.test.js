import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"
import { computed, defineComponent, h, nextTick, reactive, ref } from "vue"

import { useChatStore } from "@/features/chat/store/chat"
import { terrariumAPI } from "@/platform/api/api"
import { partOfQuote, quoteOf, splitAnswered } from "@/state/message/answered"
import { useComposerSend } from "./useComposerSend"

const QUOTE = quoteOf({ by: "creature", turn: 1, text: "The kettle is on the stove." })
const text = (words) => ({ type: "text", text: words })

let chat
let composer
let answered
const answering = {
  of: (tab) => answered[tab] || null,
  set: (tab, quote) => (answered[tab] = quote),
  drop: (tab) => delete answered[tab],
}

beforeEach(async () => {
  localStorage.clear()
  vi.restoreAllMocks()
  setActivePinia(createPinia())
  answered = reactive({ ann: QUOTE })
  chat = useChatStore("answer-send")
  chat.activeTab = "ann"
  chat.awaitsFirstConnection = true
  chat.send = vi.fn(async () => {})
  vi.spyOn(terrariumAPI, "getCreatureCommandInventory").mockResolvedValue({
    commands: [{ name: "status" }],
    skills: [{ name: "greet", enabled: true }],
  })
  const Host = defineComponent({
    setup() {
      const tabKey = computed(() => chat.activeTab)
      composer = useComposerSend({ chat, tabKey, instance: ref({ id: "one" }), answering })
      return () => h("div")
    },
  })
  mount(Host)
  await nextTick()
})

it.each([
  ["Thank you", true],
  ["/usr/bin is empty", true],
  ["/status", false],
  ["/greet Ann", false],
])("%s: goes with what it answers: %s", async (words, goes) => {
  composer.inputText.value = words
  await composer.send()
  const [parts] = chat.send.mock.calls[0]
  expect(splitAnswered(parts)).toEqual({ quote: goes ? QUOTE : null, rest: [text(words)] })
  // A command answers nothing, so the next message still does.
  expect(answering.of("ann")).toEqual(goes ? null : QUOTE)
})

it("brings what a message answers back with it when it is taken back", () => {
  answering.drop("ann")
  composer.takeBack("ann", [partOfQuote(QUOTE), text("Thank you")])
  expect(composer.inputText.value).toBe("Thank you")
  expect(composer.attachments.value).toEqual([])
  expect(answering.of("ann")).toEqual(QUOTE)
})
