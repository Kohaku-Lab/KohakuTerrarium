/** The app of a phone learns the look of a creature whose conversation this page has not opened. */

import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

vi.mock("@/platform/api/api", async (original) => ({
  ...(await original()),
  sessionAPI: {
    getActive: async (id) => ({
      session_id: id,
      creatures: [{ creature_id: "a", name: "Shed", look: "beryl", is_lead: true }],
    }),
  },
}))

import { followPeople, peopleNow, pictured } from "@/features/atHand/people"
import { useConversationsStore } from "@/state/sessions/conversations"

let given = []

beforeEach(() => {
  vi.useFakeTimers()
  setActivePinia(createPinia())
  given = []
  window.KohakuBridge = {
    place: () => "{}",
    hand: (what, json) => {
      if (what === "people") given.push(JSON.parse(json).people)
      return "{}"
    },
  }
  const row = { is_live: true, last_active: "2026-01-01" }
  useConversationsStore().rows = [
    { ...row, id: "g1", runtime_id: "g1", saved_name: "shed" },
    { ...row, id: "old", runtime_id: "", saved_name: "old", is_live: false },
  ]
})

afterEach(() => {
  vi.useRealTimers()
  delete window.KohakuBridge
})

it("asks for the look of what runs, and names none for what sleeps", async () => {
  const stop = followPeople()
  await vi.advanceTimersByTimeAsync(5000)
  stop()
  const looks = Object.fromEntries(peopleNow().map((one) => [one.place, one.look]))
  expect(looks).toEqual({ "talk/shed": "beryl", "talk/old": undefined })
  expect(await pictured({ who: "x", look: undefined })).toEqual({ who: "x" })
  const [shed, old] = given.at(-1)
  expect(shed).toHaveProperty("face")
  expect(old).not.toHaveProperty("face")
})
