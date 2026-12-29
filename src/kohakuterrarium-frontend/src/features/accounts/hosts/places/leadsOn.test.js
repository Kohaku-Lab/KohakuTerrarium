import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

import LostComputer from "@/features/accounts/hosts/places/LostComputer.vue"
import ToComputer from "@/features/accounts/hosts/places/ToComputer.vue"
import { lostComputer } from "@/features/accounts/hosts/places/useAppPlace"

const LOST = "http://192.168.1.20:8031"
const OTHER = "http://192.168.1.30:8031"

const answers = {}
const shown = []
let asked

beforeEach(() => {
  vi.useFakeTimers()
  setActivePinia(createPinia())
  asked = []
  vi.stubGlobal("location", { origin: "http://127.0.0.1:1", assign: (url) => asked.push(url) })
  vi.stubGlobal(
    "fetch",
    (url) => new Promise((answer, fail) => (answers[new URL(url).origin] = { answer, fail })),
  )
  lostComputer.value = { url: LOST, name: "Desk", unpaired: false }
  shown.push(mount(LostComputer), mount(ToComputer))
})
afterEach(() => {
  shown.splice(0).forEach((one) => one.unmount())
  lostComputer.value = null
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

const says = async (origin) => {
  answers[origin].answer(new Response('{"status":"ok"}'))
  await flushPromises()
}

async function typeTheCode() {
  const page = shown[1]
  if (
    page.find("[data-test=to-computer-type]").exists() &&
    !page.find("[data-test=to-computer-go]").exists()
  )
    await page.get("[data-test=to-computer-type]").trigger("click")
  await page.get("[data-test=to-computer-address]").setValue(OTHER)
  await page.get("[data-test=to-computer-code]").setValue("ABCD-2345")
  await page.get("form").trigger("submit")
}

it("a lost computer that is back does not take the place of the one whose code the user gave", async () => {
  await vi.advanceTimersByTimeAsync(5000)
  await typeTheCode()
  await says(LOST)
  await vi.advanceTimersByTimeAsync(5000)
  await says(OTHER)
  await vi.advanceTimersByTimeAsync(30000)
  expect(asked).toEqual([`ktapp://computer?url=${encodeURIComponent(`${OTHER}/#pair=ABCD-2345`)}`])
})

it("where nothing answers at that one, the lost computer opens by itself again", async () => {
  await typeTheCode()
  answers[OTHER].fail(new TypeError())
  await flushPromises()
  answers[OTHER].fail(new TypeError())
  await flushPromises()
  await vi.advanceTimersByTimeAsync(5000)
  await says(LOST)
  expect(asked).toEqual([`ktapp://computer?url=${encodeURIComponent(LOST)}&name=Desk`])
})
