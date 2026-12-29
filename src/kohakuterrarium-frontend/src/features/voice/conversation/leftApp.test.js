import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { nextTick, ref } from "vue"
import { afterEach, expect, it, vi } from "vitest"

vi.mock("@/platform/api/voice", () => ({
  voiceAPI: {
    settings: async () => ({ models: [] }),
    hear: async () => {
      throw new Error("the server must not hear this")
    },
  },
}))

import { chooseClient } from "@/features/voice/hearing/client"
import { useConversation } from "@/features/voice/conversation/useConversation"

afterEach(() => {
  delete window.KohakuBridge
  localStorage.clear()
})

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

it("does not open the microphone or ask the server when a model of this browser is chosen", async () => {
  setActivePinia(createPinia())
  chooseClient({ selector: "ext:kt-qa/ear", label: "Ear" })
  const asked = []
  window.KohakuBridge = {
    place: () => "{}",
    hand: (what) => (asked.push(what), JSON.stringify(what === "can" ? { mic: true } : {})),
  }
  let talk
  const box = mount({
    render: () => null,
    setup() {
      talk = useConversation({
        place: () => "one",
        at: () => ({ chat: "one", tab: "Karyo" }),
        names: () => ({ names: [] }),
        write: () => null,
        send: async () => {},
      })
    },
  })
  await talk.open()
  expect(talk.state.value).toBe("failed")
  expect(talk.problem.value?.code).toBe("client_talk")
  expect(asked).not.toContain("mic-start")
  box.unmount()
})
