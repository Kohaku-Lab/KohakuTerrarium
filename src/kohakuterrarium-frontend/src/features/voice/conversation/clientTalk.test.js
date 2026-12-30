/** Talking hands-free with a recognizer of this browser: the microphone stays on and the audio does not leave. */

import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

const server = vi.hoisted(() => ({ heard: [], settings: 0, sent: 0 }))
const kept = vi.hoisted(() => new Map())
const mic = vi.hoisted(() => ({ heard: null, opens: 0 }))
const say = vi.hoisted(() => ({ loaded: [], engine: null, load: null, calls: [] }))
vi.mock("@/platform/api/voice", () => ({
  voiceAPI: {
    settings: async () => {
      server.settings++
      return { words: ["Karyo"], models: [] }
    },
    hear: async (...args) => {
      server.heard.push(args)
      throw new Error("the server must not hear this")
    },
  },
}))
vi.mock("@/features/voice/recognizers", () => ({
  browserRecognizers: {
    load: async (selector) => {
      say.loaded.push(selector)
      if (say.load) return say.load(selector)
      return say.engine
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
    if (kept.get(place)?.at === at) kept.delete(place)
  },
}))
vi.mock("@/features/voice/microphone/microphone", () => ({
  microphoneProblem: () => "",
  openMicrophone: async ({ heard }) => {
    mic.heard = heard
    mic.opens++
    return { close: async () => {} }
  },
  reasonOf: () => "failed",
}))
vi.mock("@/features/voice/reading/reader", async () => {
  const { ref } = await import("vue")
  const reading = ref(null)
  const said = { text: "" }
  return {
    reading,
    justRead: () => said.text,
    holdReading: () => {},
    goOnReading: () => {},
    stopReading: () => {
      reading.value = null
    },
    __said: said,
  }
})

import { chooseClient, clearClient, clientChosen } from "@/features/voice/hearing/client"
import { languageSaid } from "@/features/voice/prefs"
import * as reader from "@/features/voice/reading/reader"
import { useConversation } from "@/features/voice/conversation/useConversation"

const EAR = { selector: "ext:kt-qa/ear", label: "Ear" }
const FRAME = 320
const loud = (frames) => {
  const out = new Int16Array(FRAME * frames)
  out.fill(4000)
  return out
}
const quiet = (frames) => new Int16Array(FRAME * frames)
const speakInto = (samples) => {
  for (let at = 0; at + FRAME <= samples.length; at += FRAME)
    mic.heard(samples.slice(at, at + FRAME), 0.5)
}

let wrapper
let writes
function talkBox(send = async () => void server.sent++) {
  let talk
  wrapper = mount({
    render: () => null,
    setup() {
      talk = useConversation({
        place: () => "one",
        at: () => ({ chat: "one", tab: "Karyo" }),
        names: () => ({ names: ["till"], folder: "" }),
        write: (place, text) => {
          writes.push(text)
          return { again: () => false, undo: () => {}, stands: () => true }
        },
        send,
      })
    },
  })
  return talk
}

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  kept.clear()
  mic.heard = null
  mic.opens = 0
  say.loaded = []
  say.load = null
  say.calls = []
  say.engine = async (request) => {
    say.calls.push(request)
    return "what was said"
  }
  server.heard = []
  server.settings = 0
  server.sent = 0
  writes = []
  reader.__said.text = ""
  reader.reading.value = null
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  localStorage.clear()
})

it("hears a sentence in the browser, writes it down and sends it after a pause without the server", async () => {
  chooseClient(EAR)
  const talk = talkBox()
  await talk.open()
  expect(talk.state.value).toBe("open")
  expect(talk.bound.value).toEqual({ kind: "client", ...EAR })
  expect(server.settings).toBe(1)

  speakInto(quiet(20))
  speakInto(loud(15))
  expect(talk.speaks.value).toBe(true)
  speakInto(loud(40))
  speakInto(quiet(70))
  await vi.waitFor(() => expect(server.sent).toBe(1))

  expect(writes).toEqual(["what was said"])
  expect(server.heard).toHaveLength(0)
  expect(say.calls).toHaveLength(1)
  expect(say.calls[0].language).toBe(languageSaid())
  expect(say.calls[0].words).toEqual(["Karyo", "till"])
  expect(say.calls[0].signal.aborted).toBe(false)
  expect(say.calls[0].samples.length).toBeGreaterThan(16000 * 0.5)
  expect(mic.opens).toBe(1)
  expect(kept.size).toBe(0)
})

it("does not strand the next sentence behind a slow send", async () => {
  chooseClient(EAR)
  let release
  const pending = new Promise((resolve) => {
    release = resolve
  })
  const talk = talkBox(async () => {
    server.sent++
    await pending
  })
  await talk.open()
  speakInto(quiet(20))
  speakInto(loud(55))
  speakInto(quiet(70))
  await vi.waitFor(() => expect(server.sent).toBe(1))
  speakInto(loud(55))
  speakInto(quiet(70))
  release()
  await vi.waitFor(() => expect(server.sent).toBe(2))
  expect(writes).toHaveLength(2)
  expect(say.calls[1].words).toEqual(["Karyo", "till"])
  expect(server.settings).toBe(1)
  talk.end()
  await talk.open()
  expect(server.settings).toBe(2)
})

it("writes down what was said behind a slow send although a pause came", async () => {
  chooseClient(EAR)
  let release
  const talk = talkBox(async () => {
    server.sent++
    await new Promise((resolve) => (release = resolve))
  })
  await talk.open()
  speakInto(quiet(20))
  speakInto(loud(55))
  speakInto(quiet(70))
  await vi.waitFor(() => expect(server.sent).toBe(1))
  speakInto(loud(55))
  talk.pause()
  release()
  await vi.waitFor(() => expect(writes).toHaveLength(2))
  expect(server.sent).toBe(1)
})

it("saves pending speech if the recognizer disappears during a pause", async () => {
  chooseClient(EAR)
  say.engine = () => new Promise(() => {})
  const talk = talkBox()
  await talk.open()
  speakInto(quiet(20))
  speakInto(loud(55))
  talk.pause()
  say.load = async () => null
  await talk.open()
  expect(talk.problem.value).toMatchObject({ code: "client_missing", kept: true })
  expect(kept.get("one")?.model).toEqual({ kind: "client", ...EAR })
})

it("hands a thinking pause to the browser recognizer as one whole piece", async () => {
  chooseClient(EAR)
  const talk = talkBox()
  await talk.open()
  speakInto(quiet(20))
  speakInto(loud(150))
  speakInto(quiet(40))
  speakInto(loud(150))
  speakInto(quiet(175))
  await vi.waitFor(() => expect(server.sent).toBe(1))

  expect(say.calls).toHaveLength(1)
  expect(say.calls[0].samples.length / 16000).toBeGreaterThan(5.5)
  expect(server.heard).toHaveLength(0)
})

it("keeps a failed browser recording with its model and retries it locally after the model of KT is chosen", async () => {
  chooseClient(EAR)
  say.engine = async () => {
    throw new Error("boom")
  }
  const talk = talkBox()
  await talk.open()
  speakInto(quiet(20))
  speakInto(loud(30))
  speakInto(quiet(70))
  await vi.waitFor(() => expect(talk.state.value).toBe("failed"))

  expect(talk.problem.value).toMatchObject({ code: "client_failed", detail: "boom", kept: true })
  expect(server.heard).toHaveLength(0)
  expect(kept.size).toBe(1)
  const recording = kept.get("one")
  expect(recording.model).toEqual({ kind: "client", ...EAR })
  expect(recording.samples.length).toBeGreaterThan(0)
  expect(recording.at).toBeTypeOf("number")

  clearClient()
  expect(clientChosen.value).toBe(null)
  say.engine = async (request) => {
    say.calls.push(request)
    return "local retry"
  }
  await talk.open()
  await vi.waitFor(() => expect(server.sent).toBe(1))
  expect(writes).toEqual(["local retry"])
  expect(server.heard).toHaveLength(0)
  expect(say.calls).toHaveLength(1)
  expect(talk.bound.value).toEqual({ kind: "client", ...EAR })
  await vi.waitFor(() => expect(kept.size).toBe(0))
})

it("opens no microphone when the browser recognizer is missing, and hears once it is there", async () => {
  chooseClient(EAR)
  say.engine = null
  const talk = talkBox()
  await talk.open()
  expect(talk.state.value).toBe("failed")
  expect(talk.problem.value).toMatchObject({ code: "client_missing", detail: "Ear", kept: false })
  expect(mic.opens).toBe(0)
  expect(server.settings).toBe(0)

  clearClient()
  say.engine = async (request) => {
    say.calls.push(request)
    return "back again"
  }
  await talk.open()
  expect(talk.bound.value).toEqual({ kind: "client", ...EAR })
  expect(talk.state.value).toBe("open")
  expect(mic.opens).toBe(1)
  speakInto(quiet(20))
  speakInto(loud(30))
  speakInto(quiet(70))
  await vi.waitFor(() => expect(server.sent).toBe(1))
  expect(writes).toEqual(["back again"])
  expect(server.heard).toHaveLength(0)
})

it("keeps what waited when the browser recognizer disappears midway", async () => {
  chooseClient(EAR)
  const talk = talkBox()
  await talk.open()
  say.engine = null
  speakInto(quiet(20))
  speakInto(loud(30))
  speakInto(quiet(70))
  await vi.waitFor(() => expect(talk.state.value).toBe("failed"))

  expect(talk.problem.value).toMatchObject({ code: "client_missing", kept: true })
  expect(kept.size).toBe(1)
  expect(kept.get("one").model).toEqual({ kind: "client", ...EAR })
  expect(server.heard).toHaveLength(0)

  say.engine = async (request) => {
    say.calls.push(request)
    return "found again"
  }
  await talk.open()
  await vi.waitFor(() => expect(server.sent).toBe(1))
  expect(writes).toEqual(["found again"])
  expect(server.heard).toHaveLength(0)
  await vi.waitFor(() => expect(kept.size).toBe(0))
})

it("drops a late answer once the conversation ended", async () => {
  chooseClient(EAR)
  const entered = Promise.withResolvers()
  const answered = Promise.withResolvers()
  say.engine = ({ signal }) => {
    entered.resolve(signal)
    return answered.promise
  }
  const talk = talkBox()
  await talk.open()
  speakInto(quiet(20))
  speakInto(loud(30))
  speakInto(quiet(70))
  const signal = await entered.promise

  talk.end()
  expect(signal.aborted).toBe(true)
  answered.resolve("too late")
  await answered.promise
  await new Promise((resolve) => setTimeout(resolve, 0))
  expect(writes).toEqual([])
  expect(server.sent).toBe(0)
  expect(talk.state.value).toBe("off")
  expect(kept.size).toBe(0)
})

it("opens nothing when ended while the browser recognizer is still loading", async () => {
  chooseClient(EAR)
  const load = Promise.withResolvers()
  say.load = () => load.promise
  const talk = talkBox()
  const opening = talk.open()
  expect(talk.state.value).toBe("opening")
  talk.end()
  expect(talk.state.value).toBe("off")
  load.resolve(async () => "late")
  await opening
  expect(mic.opens).toBe(0)
  expect(talk.state.value).toBe("off")
  expect(server.sent).toBe(0)
})

it("drops what the speaker read aloud when the browser recognizer hears it back", async () => {
  chooseClient(EAR)
  reader.reading.value = { key: "answer" }
  reader.__said.text = "the answer we read"
  say.engine = async (request) => {
    say.calls.push(request)
    return "the answer we read"
  }
  const talk = talkBox()
  await talk.open()
  speakInto(quiet(40))
  speakInto(loud(30))
  speakInto(quiet(70))
  await vi.waitFor(() => expect(say.calls).toHaveLength(1))
  await vi.waitFor(() => expect(talk.writing.value).toBe(false))
  expect(writes).toEqual([])
  expect(server.sent).toBe(0)
  expect(kept.size).toBe(0)

  reader.reading.value = null
  say.engine = async (request) => {
    say.calls.push(request)
    return "a new question"
  }
  speakInto(loud(30))
  speakInto(quiet(70))
  await vi.waitFor(() => expect(server.sent).toBe(1))
  expect(writes).toEqual(["a new question"])
  expect(server.heard).toHaveLength(0)
})
