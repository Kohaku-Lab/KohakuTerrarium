import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

import GuestPresence from "@/features/guests/GuestPresence.vue"
import { guestsAPI } from "@/features/guests/guestsApi"

vi.mock("@/features/guests/guestsApi", () => ({ guestsAPI: { list: vi.fn() } }))

const NOW = 1_800_000_000
let guest

beforeEach(() => {
  vi.useFakeTimers({ now: NOW * 1000 })
  setActivePinia(createPinia())
  guest = { guest_id: "g1", here: true, waiting: true, last_seen: NOW }
  guestsAPI.list.mockReset().mockImplementation(async () => ({ guests: [guest] }))
})
afterEach(() => vi.useRealTimers())

it("says whether a message is heard now, and notices when the agent goes silent", async () => {
  const wrapper = mount(GuestPresence, { props: { sessionId: "s1", guestId: "g1" } })
  await flushPromises()
  expect(guestsAPI.list).toHaveBeenCalledWith("s1")
  expect(wrapper.text()).toBe("Symbiont · waiting for messages")

  guest = { ...guest, waiting: false, last_seen: NOW - 12 * 60 }
  await vi.advanceTimersByTimeAsync(5000)
  expect(wrapper.text()).toContain("here 12 min ago · reads messages when it looks")

  guest = { guest_id: "g1", here: false }
  await vi.advanceTimersByTimeAsync(5000)
  expect(wrapper.text()).toContain("away")

  // A server that does not answer for a moment changes nothing.
  guestsAPI.list.mockRejectedValueOnce(new Error("offline"))
  await vi.advanceTimersByTimeAsync(5000)
  expect(wrapper.text()).toContain("away")
  wrapper.unmount()
})
