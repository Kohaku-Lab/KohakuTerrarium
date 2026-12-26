/** In the app of a phone the one microphone is KT's own, or the screen of the phone where no model hears. */

import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import { effectScope, nextTick, ref } from "vue"

const server = vi.hoisted(() => ({ models: [], heard: 0 }))
vi.mock("@/platform/api/voice", () => ({
  voiceAPI: {
    settings: async () => ({
      model: "",
      usual: server.models[0]?.selector || "",
      models: server.models,
    }),
    hear: async () => {
      server.heard++
      return { text: "from the model", name: "Whisper" }
    },
  },
}))
vi.mock("@/platform/prefs/keptRecordings", () => ({
  keepRecording: async () => {},
  keptRecording: async () => null,
  dropRecording: async () => {},
}))

import { hearingModel } from "@/features/voice/hearing/model"
import { useVoiceBox } from "@/features/voice/hearing/useVoiceBox"
import { useVoiceInput } from "@/features/voice/hearing/useVoiceInput"

let asked = []
/** Whether the phone takes its time to open the microphone. */
let slow = false
let scope
const tell = (what, detail) =>
  window.dispatchEvent(new CustomEvent("kt-hand", { detail: { what, detail } }))

/** A message box that has "Hello" in it. */
function box() {
  const text = ref("Hello")
  scope = effectScope()
  const voice = scope.run(() => useVoiceBox({ text, box: () => null, place: "one" }))
  return { text, voice }
}

beforeEach(() => {
  setActivePinia(createPinia())
  asked = []
  slow = false
  Object.assign(server, { models: [], heard: 0 })
  hearingModel.value = ""
  window.KohakuBridge = {
    place: () => "{}",
    hand: (what) => {
      asked.push(what)
      if (what === "mic-start") queueMicrotask(() => !slow && tell("mic", { state: "on" }))
      if (what === "mic-stop") {
        const second = btoa(String.fromCharCode(...new Uint8Array(32000)))
        queueMicrotask(() => (tell("mic", { pcm: second }), tell("mic", { state: "off" })))
      }
      return JSON.stringify(what === "can" ? { speak: true, mic: true } : {})
    },
  }
})

afterEach(() => {
  scope.stop()
  delete window.KohakuBridge
})

it("opens the screen of the phone without a model, and keeps its words when the button is let go meanwhile", async () => {
  const { text, voice } = box()
  void voice.start()
  await vi.waitFor(() => expect(asked).toContain("speak"))
  // The screen of the phone took the finger from the button.
  void voice.stop()
  tell("spoken", { text: "paint it green" })
  await vi.waitFor(() => expect(voice.state.value).toBe("written"))
  expect(text.value).toBe("Hello paint it green")
  expect(asked).not.toContain("mic-start")
  voice.undo()
  await nextTick()
  expect(text.value).toBe("Hello")
})

it("writes down what was heard until the app was left", async () => {
  server.models = [{ selector: "a/w", name: "Whisper", provider_title: "A" }]
  const { text, voice } = box()
  await voice.start()
  tell("mic", { pcm: btoa("\0".repeat(32000)) })
  tell("mic", { state: "off" })
  await vi.waitFor(() => expect(voice.state.value).toBe("written"))
  expect(text.value).toBe("Hello from the model")
  expect(asked).not.toContain("mic-stop")
})

it("keeps the second recording when the first was thrown away while it opened", async () => {
  server.models = [{ selector: "a/w", name: "Whisper", provider_title: "A" }]
  const { text, voice } = box()
  slow = true
  void voice.start()
  await vi.waitFor(() => expect(asked).toContain("mic-start"))
  await voice.cancel()
  slow = false
  const second = voice.start()
  tell("mic", { state: "on" })
  await second
  expect(voice.state.value).toBe("recording")
  await voice.stop()
  expect(text.value).toBe("Hello from the model")
})

it("shows nothing wrong when the app was left before it recorded", async () => {
  server.models = [{ selector: "a/w", name: "Whisper", provider_title: "A" }]
  const { voice } = box()
  slow = true
  void voice.start()
  await vi.waitFor(() => expect(asked).toContain("mic-start"))
  tell("mic", { state: "off" })
  await vi.waitFor(() => expect(voice.state.value).toBe("idle"))
})

it("records by itself where a model hears", async () => {
  server.models = [{ selector: "a/w", name: "Whisper", provider_title: "A" }]
  const { text, voice } = box()
  await voice.start()
  expect(voice.state.value).toBe("recording")
  await voice.stop()
  expect([text.value, server.heard]).toEqual(["Hello from the model", 1])
  expect(asked).not.toContain("speak")
})

it("begins once the conversation is open that was still loading at the press, unless it was let go", async () => {
  server.models = [{ selector: "a/w", name: "Whisper", provider_title: "A" }]
  const [place, put] = [ref(""), []]
  const write = (where, text) => (put.push([where, text]), { stands: () => true, undo() {} })
  scope = effectScope()
  const voice = scope.run(() =>
    useVoiceInput({ place: () => place.value, names: () => ({ names: [] }), write }),
  )
  await voice.start()
  expect(voice.state.value).toBe("opening")
  await voice.stop()
  place.value = "one"
  await nextTick()
  expect([voice.state.value, asked.includes("mic-start")]).toEqual(["idle", false])

  place.value = ""
  await nextTick()
  await voice.start()
  place.value = "two"
  await vi.waitFor(() => expect(voice.state.value).toBe("recording"))
  await voice.stop()
  expect(put).toEqual([["two", "from the model"]])
})
