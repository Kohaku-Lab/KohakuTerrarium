import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { nextTick, ref } from "vue"
import { afterEach, expect, it, vi } from "vitest"

vi.mock("@/platform/api/voice", () => ({ voiceAPI: { settings: async () => ({ models: [] }) } }))

import { useConversation } from "@/features/voice/conversation/useConversation"

afterEach(() => delete window.KohakuBridge)

it("is paused when the app of a phone is left before anything was heard, and goes on when asked", async () => {
  setActivePinia(createPinia())
  let answer = "off"
  window.KohakuBridge = {
    place: () => "{}",
    hand: (what) => {
      const detail = { what: "mic", detail: { state: answer } }
      if (what === "mic-start")
        queueMicrotask(() => window.dispatchEvent(new CustomEvent("kt-hand", { detail })))
      return JSON.stringify(what === "can" ? { mic: true } : {})
    },
  }
  let talk
  // Still being loaded when the user presses.
  const place = ref("")
  const box = mount({
    render: () => null,
    setup() {
      talk = useConversation({
        place: () => place.value,
        at: () => ({ chat: "one", tab: "Karyo" }),
        names: () => ({ names: [] }),
        write: () => null,
        send: async () => {},
      })
    },
  })
  await talk.open()
  expect(talk.state.value).toBe("opening")
  place.value = "one"
  await nextTick()
  await vi.waitFor(() => expect([talk.state.value, talk.reason.value]).toEqual(["paused", "away"]))
  answer = "on"
  await talk.open()
  expect(talk.state.value).toBe("open")
  box.unmount()
  expect(talk.state.value).toBe("off")
})
