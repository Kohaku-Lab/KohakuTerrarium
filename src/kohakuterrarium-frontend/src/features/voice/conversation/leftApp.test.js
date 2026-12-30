import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { nextTick, ref } from "vue"
import { afterEach, expect, it, vi } from "vitest"

const look = vi.hoisted(() => ({ loaded: [] }))
vi.mock("@/platform/api/voice", () => ({
  voiceAPI: {
    settings: async () => ({ models: [] }),
    hear: async () => {
      throw new Error("the server must not hear this")
    },
  },
}))
vi.mock("@/features/voice/recognizers", () => ({
  browserRecognizers: {
    load: async (selector) => {
      look.loaded.push(selector)
      return async () => "words"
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
      if (what === "mic-stop")
        queueMicrotask(() =>
          window.dispatchEvent(
            new CustomEvent("kt-hand", { detail: { what: "mic", detail: { state: "off" } } }),
          ),
        )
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

it("uses a model of this browser with the microphone of the phone", async () => {
  setActivePinia(createPinia())
  look.loaded = []
  chooseClient({ selector: "ext:kt-qa/ear", label: "Ear" })
  const asked = []
  window.KohakuBridge = {
    place: () => "{}",
    hand: (what) => {
      asked.push(what)
      if (what === "mic-start")
        queueMicrotask(() =>
          window.dispatchEvent(
            new CustomEvent("kt-hand", {
              detail: { what: "mic", detail: { state: "on" } },
            }),
          ),
        )
      if (what === "mic-stop")
        queueMicrotask(() =>
          window.dispatchEvent(
            new CustomEvent("kt-hand", {
              detail: { what: "mic", detail: { state: "off" } },
            }),
          ),
        )
      return JSON.stringify(what === "can" ? { mic: true } : {})
    },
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
  expect(talk.state.value).toBe("open")
  expect(talk.bound.value).toEqual({
    kind: "client",
    selector: "ext:kt-qa/ear",
    label: "Ear",
  })
  expect(asked).toContain("mic-start")
  expect(look.loaded).toEqual(["ext:kt-qa/ear"])
  box.unmount()
  expect(talk.state.value).toBe("off")
})
