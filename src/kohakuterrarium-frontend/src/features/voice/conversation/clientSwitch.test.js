/** A conversation begun with the model of KT keeps what was said when a model of this browser is chosen midway. */

import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

const server = vi.hoisted(() => ({ heard: [], sent: 0, writes: [] }))
const kept = vi.hoisted(() => new Map())
const mic = vi.hoisted(() => ({ heard: null }))
vi.mock("@/platform/api/voice", () => ({
  voiceAPI: {
    settings: async () => ({
      model: "ear-1",
      usual: "ear-1",
      models: [{ selector: "ear-1", name: "Ear", provider_title: "", available: true, near: true }],
    }),
    hear: async (wav, said, signal) => {
      server.heard.push({ wav, said, signal })
      return { text: "what a piece", name: "Ear" }
    },
  },
}))
vi.mock("@/platform/prefs/keptRecordings", () => ({
  keepRecording: async (place, recording) => void kept.set(place, structuredClone(recording)),
  keptRecording: async (place) => kept.get(place) ?? null,
  dropRecording: async (place) => void kept.delete(place),
}))
vi.mock("@/features/voice/microphone/microphone", () => ({
  microphoneProblem: () => "",
  openMicrophone: async ({ heard }) => {
    mic.heard = heard
    return { close: async () => {} }
  },
  reasonOf: () => "failed",
}))

import { chooseClient, clearClient } from "@/features/voice/hearing/client"
import { useConversation } from "@/features/voice/conversation/useConversation"

const FRAME = 320
const loud = (frames) => {
  const out = new Int16Array(FRAME * frames)
  out.fill(4000)
  return out
}
const quiet = (frames) => new Int16Array(FRAME * frames)
const say = (samples) => {
  for (let at = 0; at + FRAME <= samples.length; at += FRAME)
    mic.heard(samples.slice(at, at + FRAME), 0.5)
}

let wrapper
function talkBox() {
  let talk
  wrapper = mount({
    render: () => null,
    setup() {
      talk = useConversation({
        place: () => "one",
        at: () => ({ chat: "one", tab: "Karyo" }),
        names: () => ({ names: [], folder: "" }),
        write: (place, text) => {
          server.writes.push(text)
          return { again: () => false, undo: () => {}, stands: () => true }
        },
        send: async () => void server.sent++,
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
  server.heard = []
  server.writes = []
  server.sent = 0
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  localStorage.clear()
})

it("keeps what was said when this browser is chosen midway, and sends it only after the model of KT is back", async () => {
  const talk = talkBox()
  await talk.open()
  expect(talk.state.value).toBe("open")
  say(quiet(20))
  say(loud(15))
  chooseClient({ selector: "ext:kt-qa/ear", label: "Ear" })
  say(loud(40))
  say(quiet(20))
  expect(talk.state.value).toBe("failed")
  expect(talk.problem.value).toMatchObject({ code: "client_talk", kept: true })
  expect(server.heard).toHaveLength(0)
  expect(kept.size).toBe(1)
  expect(kept.get("one").samples.length).toBeGreaterThan(0)
  expect(talk.writing.value).toBe(true)

  // Trying again while the model of this browser is chosen sends nothing either.
  await talk.open()
  expect(talk.problem.value).toMatchObject({ code: "client_talk", kept: true })
  expect(server.heard).toHaveLength(0)
  expect(kept.size).toBe(1)

  // Back on the model of KT, what waited is written down and sent.
  clearClient()
  await talk.open()
  await vi.waitFor(() => expect(server.sent).toBe(1))
  expect(server.heard).toHaveLength(1)
  expect(server.writes).toEqual(["what a piece"])
  await vi.waitFor(() => expect(kept.size).toBe(0))
})
