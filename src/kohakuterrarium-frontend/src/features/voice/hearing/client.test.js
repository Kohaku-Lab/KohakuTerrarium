/** Recording loss, explicit destinations and late responses that are hard to trigger through the page. */

import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import { defineComponent, effectScope, h, ref } from "vue"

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
vi.mock("@/features/voice/microphone/microphone", async (original) => ({
  ...(await original()),
  microphoneProblem: () => "",
  openMicrophone: async ({ heard }) => {
    if (device.open) await device.open
    device.heard = heard
    return {
      close: async () => {
        if (device.close) await device.close(heard)
      },
    }
  },
}))

import { chooseClient, clearClient, currentClient } from "./client"
import { useVoiceBox } from "./useVoiceBox"
import { useVoiceInput } from "./useVoiceInput"
import VoiceLine from "./VoiceLine.vue"

const ear = { selector: "ext:kt-qa/ear", label: "Ear" }
let scope, voice, text
beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  kept.clear()
  server.heard = []
  server.reply = null
  chooseClient(ear)
  device.open = null
  device.close = null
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

it("reports a current microphone denial and lets the user try again", async () => {
  device.open = Promise.reject(new DOMException("", "NotAllowedError"))
  await voice.start()
  expect(voice.problem.value.code).toBe("denied")
  device.open = null
  await start()
  await voice.stop()
  expect(text.value).toBe("words")
})

it("lets another input stop a restarted recording after the first opening fails late", async () => {
  const first = Promise.withResolvers()
  device.open = first.promise
  const opening = voice.start()
  await flushPromises()
  await voice.cancel()
  device.open = null
  await start()
  first.reject(new Error("device unavailable"))
  await opening
  expect(voice.state.value).toBe("recording")

  const other = scope.run(() => useVoiceBox({ text: ref(""), box: () => null, place: "two" }))
  await other.start()
  await flushPromises()
  expect(text.value).toBe("words")
  expect(other.state.value).toBe("recording")
})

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

it("keeps previews in their own draft while finishing after a switch", async () => {
  const place = ref("A")
  const final = Promise.withResolvers()
  const written = []
  device.recognize.live = async ({ audio, preview }) => {
    for await (const block of audio) preview(`heard ${block.length}`)
    preview("late words")
    return final.promise
  }
  const host = mount(
    defineComponent({
      setup() {
        voice = useVoiceInput({
          place: () => place.value,
          names: () => ({}),
          write: (key, words) => written.push([key, words]),
        })
        return () => h(VoiceLine, { voice })
      },
    }),
  )
  await start()
  await vi.waitFor(() => expect(host.text()).toContain("heard 16000"))
  place.value = "B"
  await vi.waitFor(() => expect(voice.state.value).toBe("writing"))
  await flushPromises()
  expect(voice.preview.value).toBe("")
  expect(host.find('[data-test="voice-preview"]').exists()).toBe(false)
  final.resolve("complete")
  await vi.waitFor(() => expect(written).toEqual([["A", "complete"]]))
  host.unmount()
})

it("previews live from 6400 samples and writes its final once after the closing tail", async () => {
  device.recognize.live = async ({ audio, preview }) => {
    let heard = 0
    for await (const block of audio) {
      heard += block.length
      preview(`p${heard}`)
    }
    return `final ${heard}`
  }

  await voice.start()
  device.heard(new Int16Array(6000), 0.3)
  await flushPromises()
  expect(voice.preview.value).toBe("")
  device.heard(new Int16Array(400), 0.3)
  await vi.waitFor(() => expect(voice.preview.value).toBe("p6400"))
  expect(text.value).toBe("")
  expect(voice.state.value).toBe("recording")

  device.close = async () => device.heard(new Int16Array(800), 0.2)
  await voice.stop()
  expect(text.value).toBe("final 7200")
  expect(voice.preview.value).toBe("")
})

it("aborts live at cancel while keeping the closing tail for whole retry of dropped audio", async () => {
  let liveSignal
  device.recognize = async ({ samples }) => `batch ${samples.length}`
  device.recognize.live = async ({ audio, preview, signal }) => {
    liveSignal = signal
    for await (const block of audio) preview(`p${block.length}`)
    return "not committed"
  }

  await start()
  await vi.waitFor(() => expect(voice.preview.value).toBe("p16000"))
  device.close = async () => device.heard(new Int16Array(1000), 0.2)
  const cancelling = voice.cancel()
  expect(liveSignal.aborted).toBe(true)
  expect(voice.preview.value).toBe("")
  await cancelling
  expect(voice.state.value).toBe("dropped")

  await voice.retry()
  expect(text.value).toBe("batch 17000")
})

it("never starts live when the tail arriving during cancel crosses 6400 samples", async () => {
  const delivered = []
  device.recognize.live = async ({ audio }) => {
    for await (const block of audio) delivered.push(block)
    return ""
  }
  await voice.start()
  device.heard(new Int16Array(6000), 0.3)
  device.close = async () => device.heard(new Int16Array(1000), 0.2)
  await voice.cancel()
  expect(voice.state.value).toBe("dropped")
  await flushPromises()
  expect(delivered).toEqual([])
  expect(voice.preview.value).toBe("")
})

it("discards a late live result after cancelling writing", async () => {
  const entered = Promise.withResolvers()
  const release = Promise.withResolvers()
  let liveSignal
  device.recognize.live = async ({ audio, signal }) => {
    liveSignal = signal
    for await (const block of audio) void block
    entered.resolve()
    return release.promise
  }
  await start()
  const stopping = voice.stop()
  await entered.promise
  expect(voice.state.value).toBe("writing")

  await voice.cancel()
  expect(liveSignal.aborted).toBe(true)
  expect(voice.state.value).toBe("dropped")
  release.resolve("late words")
  await stopping
  expect(text.value).toBe("")
  expect(voice.state.value).toBe("dropped")
})
