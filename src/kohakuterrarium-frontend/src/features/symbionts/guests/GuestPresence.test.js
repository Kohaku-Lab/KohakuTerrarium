import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import { h, nextTick } from "vue"

import GuestPresence from "@/features/symbionts/guests/GuestPresence.vue"
import UnheardNote from "@/features/symbionts/guests/UnheardNote.vue"
import { guestsAPI } from "@/features/symbionts/guests/guestsApi"
import { useGuest } from "@/features/symbionts/guests/useGuest"

vi.mock("@/features/symbionts/guests/guestsApi", () => ({ guestsAPI: { list: vi.fn() } }))

const NOW = new Date(2027, 0, 5, 14, 2).getTime()
let guest

beforeEach(() => {
  vi.useFakeTimers({ now: NOW })
  setActivePinia(createPinia())
  guest = { guest_id: "g1", here: true, waiting: true, last_seen: NOW / 1000, unheard: null }
  guestsAPI.list.mockReset().mockImplementation(async () => ({ guests: [guest] }))
})
afterEach(() => vi.useRealTimers())

const Chat = {
  setup() {
    const { row } = useGuest(
      () => "s1",
      () => "g1",
    )
    return () =>
      h("div", [
        h(UnheardNote, { name: "claude", row: row.value }),
        h(GuestPresence, { row: row.value }),
      ])
  },
}

it("says whether a message is heard now, since when not, and what then becomes of it", async () => {
  const wrapper = mount(Chat)
  await flushPromises()
  expect(guestsAPI.list).toHaveBeenCalledWith("s1")
  expect(wrapper.text()).toBe("outside KT · waiting for messages")

  const later = async (changed) => {
    guest = { ...guest, ...changed }
    await vi.advanceTimersByTimeAsync(5000)
    await nextTick()
    return wrapper.text()
  }
  const since = NOW / 1000
  // Nothing was written to it, so there is nothing to say about a message.
  expect(await later({ waiting: false, deaf_since: since })).toMatch(
    /^outside KT · not listening since .*2:02/,
  )
  expect(await later({ unheard: since })).toMatch(
    /^claude has not been listening since .*2:02.*its own program/,
  )
  const busy = await later({ works: true })
  expect(busy).toMatch(/^claude has been busy since .*2:02.*when it is done/)
  expect(busy).not.toContain("its own program")
  // It listens and has it in a moment.
  expect(await later({ waiting: true })).toBe("outside KT · waiting for messages")
  expect(await later({ here: false, waiting: false, unheard: null })).toContain("away")

  // A server that does not answer for a moment changes nothing.
  guestsAPI.list.mockRejectedValueOnce(new Error("offline"))
  expect(await later({ here: true })).toContain("away")
  wrapper.unmount()
})
