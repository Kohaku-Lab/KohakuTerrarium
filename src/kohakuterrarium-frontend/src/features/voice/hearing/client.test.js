/** Recording loss and late responses that are hard to trigger through the page. */

import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import { effectScope, ref } from "vue"

const device = vi.hoisted(() => ({}))
const kept = vi.hoisted(() => new Map())
vi.mock("@/features/voice/recognizers", () => ({
  browserRecognizers: { load: async () => device.recognize },
}))
vi.mock("@/platform/api/voice", () => ({
  voiceAPI: { settings: async () => ({ models: [] }), hear: async () => ({}) },
}))
vi.mock("@/platform/prefs/keptRecordings", () => ({
  keepRecording: async (place, recording) => void kept.set(place, structuredClone(recording)),
  keptRecording: async (place) => kept.get(place),
  dropRecording: async (place) => void kept.delete(place),
}))
vi.mock("@/features/voice/microphone/microphone", () => ({
  microphoneProblem: () => "",
  openMicrophone: async ({ heard }) => {
    device.heard = heard
    return { close: async () => {} }
  },
}))

import { chooseClient, clearClient } from "./client"
import { useVoiceBox } from "./useVoiceBox"

const ear = { selector: "ext:kt-qa/ear", label: "Ear" }
let scope, voice, text
beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  kept.clear()
  chooseClient(ear)
  device.recognize = async () => "words"
  text = ref("")
  scope = effectScope()
  voice = scope.run(() => useVoiceBox({ text, box: () => null, place: "one" }))
})

afterEach(() => {
  scope.stop()
  delete window.KohakuBridge
})

async function start() {
  await voice.start()
  device.heard(new Int16Array(16000), 0.5)
}

it.each([undefined, null, { text: "wrong type" }])(
  "keeps the original audio for retry on malformed result %j",
  async (result) => {
    device.recognize = async ({ samples }) => {
      samples.fill(1)
      return result
    }
    await start()
    await voice.stop()
    expect(voice.problem.value).toMatchObject({ code: "client_failed", kept: true })
    expect(kept.size).toBe(1)
    device.recognize = async ({ samples }) => (samples[0] === 0 ? "original" : "corrupt")
    await voice.retry()
    expect(text.value).toBe("original")
  },
)

it("keeps audio if KT returns no transcript", async () => {
  clearClient()
  await start()
  await voice.stop()
  expect(voice.hasRecording.value).toBe(true)
  expect(kept.size).toBe(1)
})

it("can retry if the input box could not accept the result", async () => {
  const field = () => {
    throw new Error("field unavailable")
  }
  voice = scope.run(() => useVoiceBox({ text, box: field, place: "one" }))
  await start()
  await voice.stop()
  expect(voice.hasRecording.value).toBe(true)
  expect(kept.size).toBe(1)
})

it("discards silence, not a failed transcription", async () => {
  device.recognize = async () => "  "
  await start()
  await voice.stop()
  expect(voice.problem.value.code).toBe("silent")
  expect(kept.size).toBe(0)
})

it("uses browser dictation for a recording saved before source binding", async () => {
  kept.set("one", { samples: new Int16Array(16000) })
  await voice.showKept()
  await voice.retry()
  expect(text.value).toBe("words")
})

it("ignores a recognizer that resolves after cancellation", async () => {
  const entered = Promise.withResolvers()
  const result = Promise.withResolvers()
  device.recognize = ({ signal }) => {
    entered.resolve(signal)
    return result.promise
  }
  await start()
  const writing = voice.stop()
  const signal = await entered.promise
  await voice.cancel()
  expect(signal.aborted).toBe(true)
  result.resolve("late words")
  await writing
  expect(voice.state.value).toBe("dropped")
  expect(text.value).toBe("")
})

it("does not switch destinations during a server recording", async () => {
  clearClient()
  await start()
  chooseClient(ear)
  await voice.stop()
  expect(voice.problem.value).toMatchObject({ code: "model_changed", kept: true })
  expect(text.value).toBe("")
})

it("uses the chosen browser model even when the phone offers speech input", async () => {
  window.KohakuBridge = {
    place: () => "{}",
    hand: (what) => JSON.stringify(what === "can" ? { speak: true } : {}),
  }
  await start()
  await voice.stop()
  expect(text.value).toBe("words")
})
