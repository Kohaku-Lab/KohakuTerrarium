/** Changing the browser preference must not redirect a live microphone or break End. */
import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, expect, it, vi } from "vitest"

import { chooseClient, clearClient } from "@/features/voice/hearing/client"
import { useConversation } from "@/features/voice/conversation/useConversation"

const mic = vi.hoisted(() => ({}))
vi.mock("@/features/voice/microphone/microphone", () => ({
  microphoneProblem: () => "",
  openMicrophone: async ({ heard }) => {
    mic.feed = (frames, level) => {
      for (let i = 0; i < frames; i++) heard(new Int16Array(320).fill(level), 0.5)
    }
    return { close() {} }
  },
}))
vi.mock("@/platform/api/voice", () => ({
  voiceAPI: { settings: async () => ({ models: [] }), hear: async () => ({ text: "host" }) },
}))
vi.mock("@/features/voice/recognizers", () => ({
  browserRecognizers: { load: async () => async () => "browser" },
}))

let wrapper
function start() {
  setActivePinia(createPinia())
  clearClient()
  let talk, draft
  const sent = []
  wrapper = mount({
    render: () => null,
    setup() {
      talk = useConversation({
        place: () => "one",
        at: () => ({ chat: "one", tab: "Karyo" }),
        names: () => ({}),
        write: (_, text) => {
          draft = text
        },
        send: async () => sent.push(draft),
      })
    },
  })
  return { talk, sent }
}

afterEach(() => {
  wrapper.unmount()
  clearClient()
})
const ear = { selector: "ext:qa/ear", label: "Ear" }

it("keeps the route through a pause and uses the new preference only after End", async () => {
  const { talk, sent } = start()
  for (const [i, expected] of ["host", "host", "browser"].entries()) {
    await talk.open()
    mic.feed(25, 0)
    mic.feed(55, 4000)
    if (!i) chooseClient(ear)
    if (i === 2) clearClient()
    mic.feed(70, 0)
    await vi.waitFor(() => expect(sent[i]).toBe(expected))
    if (!i) talk.pause()
    else talk.end()
  }
})

it("ends while speaking even if a browser model was selected in another tab", async () => {
  const { talk, sent } = start()
  await talk.open()
  mic.feed(25, 0)
  mic.feed(55, 4000)
  chooseClient(ear)
  talk.end()
  expect(talk.state.value).toBe("off")
  expect(sent).toEqual([])
})
