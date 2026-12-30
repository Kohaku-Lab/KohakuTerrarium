/** Recording loss, explicit destinations and late responses that are hard to trigger through the page. */

import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import { effectScope, ref } from "vue"

const device = vi.hoisted(() => ({}))
const kept = vi.hoisted(() => new Map())
const server = vi.hoisted(() => ({ heard: [], reply: null }))
vi.mock("@/features/voice/recognizers", () => ({
  browserRecognizers: { load: async () => device.recognize },
}))
vi.mock("@/platform/api/voice", () => ({
  voiceAPI: {
    settings: async () => ({ models: [], words: [] }),
    hear: async (wav, said, signal) => {
      server.heard.push({ wav, said, signal })
      if (server.reply) return server.reply(wav, said, signal)
      return { text: "from the server", name: "KT" }
    },
  },
}))
vi.mock("@/platform/prefs/keptRecordings", () => ({
  keepRecording: async (place, recording) => {
    const at = (recording.at ??= Date.now())
    kept.set(place, structuredClone(recording))
    return at
  },
  keptRecording: async (place) => kept.get(place) ?? null,
  dropRecording: async (place, at) => {
    if (at == null) return
    const stored = kept.get(place)
    if (stored && stored.at === at) kept.delete(place)
  },
}))
vi.mock("@/features/voice/microphone/microphone", () => ({
  microphoneProblem: () => "",
  openMicrophone: async ({ heard }) => {
    device.heard = heard
    return { close: async () => {} }
  },
}))

import { chooseClient, clearClient, currentClient } from "./client"
import { useVoiceBox } from "./useVoiceBox"

const ear = { selector: "ext:kt-qa/ear", label: "Ear" }
let scope, voice, text
beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  kept.clear()
  server.heard = []
  server.reply = null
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

const failedCall = () => {
  throw { response: { data: { detail: { code: "failed" } } } }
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
  server.reply = async () => ({})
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
  expect(voice.problem.value.code).toBe("failed")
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
  kept.set("one", { samples: new Int16Array(16000), at: 123 })
  await voice.showKept()
  await voice.retry()
  expect(text.value).toBe("words")
  expect(kept.size).toBe(0)
})

it("uploads a recording saved before source binding when the model of KT is chosen", async () => {
  clearClient()
  kept.set("one", { samples: new Int16Array(16000), at: 123 })
  await voice.showKept()
  await voice.retry()
  expect(text.value).toBe("from the server")
  expect(server.heard).toHaveLength(1)
  expect(kept.size).toBe(0)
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
  expect(voice.retryBlocked.value).toBe(true)
  expect(voice.retryOptions.value.map((one) => one.kind)).toEqual(["server", "client"])
})

it("retries a browser recording once with the model of KT, without changing the choice", async () => {
  let local = 0
  device.recognize = async () => {
    local++
    throw new Error("engine broke")
  }
  await start()
  await voice.stop()
  expect(voice.problem.value).toMatchObject({ code: "client_failed", kept: true })
  expect(voice.retryBlocked.value).toBe(false)
  expect(voice.retryOptions.value.map((one) => one.kind)).toEqual(["server"])
  await voice.retryWith(voice.retryOptions.value[0].source)
  expect(text.value).toBe("from the server")
  expect(server.heard).toHaveLength(1)
  expect(currentClient()).toEqual({ selector: ear.selector, label: ear.label })
  expect(kept.size).toBe(0)

  // What is recorded next still goes to the browser model.
  device.recognize = async () => (local++, "in the browser")
  await start()
  await voice.stop()
  expect(text.value).toBe("from the server in the browser")
  expect(local).toBe(2)
  expect(server.heard).toHaveLength(1)
})

it("goes back to the bound recognizer after a one-shot try with the model of KT", async () => {
  device.recognize = async () => {
    throw new Error("engine broke")
  }
  await start()
  await voice.stop()
  server.reply = failedCall
  await voice.retryWith({ kind: "server" })
  expect(voice.problem.value).toMatchObject({ code: "failed", kept: true })
  expect(server.heard).toHaveLength(1)
  device.recognize = async () => "local again"
  await voice.retry()
  expect(text.value).toBe("local again")
  expect(server.heard).toHaveLength(1)
})

it("lets a recording of the model of KT go out once while a browser model is chosen", async () => {
  clearClient()
  server.reply = failedCall
  await start()
  await voice.stop()
  expect(voice.problem.value).toMatchObject({ code: "failed", kept: true })
  server.reply = null
  chooseClient(ear)
  expect(voice.retryBlocked.value).toBe(true)
  await voice.retry()
  expect(voice.problem.value).toMatchObject({ code: "model_changed", kept: true })
  expect(server.heard).toHaveLength(1)
  expect(currentClient()?.selector).toBe(ear.selector)
  await voice.retryWith({ kind: "server" })
  expect(text.value).toBe("from the server")
  expect(server.heard).toHaveLength(2)
  expect(currentClient()?.selector).toBe(ear.selector)
})

it("lets a recording of the model of KT go through the browser recognizer once", async () => {
  clearClient()
  server.reply = failedCall
  await start()
  await voice.stop()
  chooseClient(ear)
  await voice.retry()
  expect(voice.problem.value.code).toBe("model_changed")
  device.recognize = async () => "in the browser"
  await voice.retryWith(voice.retryOptions.value.find((one) => one.kind === "client").source)
  expect(text.value).toBe("in the browser")
  expect(server.heard).toHaveLength(1)
  expect(currentClient()?.selector).toBe(ear.selector)
})

it("does not delete a newer recording of the same conversation", async () => {
  device.recognize = async () => {
    throw new Error("first try broke")
  }
  await start()
  await voice.stop()
  const mine = kept.get("one")
  kept.set("one", { place: "one", at: mine.at + 1, samples: new Int16Array(16000) })
  device.recognize = async () => "written after all"
  await voice.retry()
  expect(text.value).toBe("written after all")
  expect(kept.get("one")?.at).toBe(mine.at + 1)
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
