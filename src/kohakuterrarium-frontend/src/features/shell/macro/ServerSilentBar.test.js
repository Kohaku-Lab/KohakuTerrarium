import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

import ServerSilentBar from "./ServerSilentBar.vue"
import { backendState } from "@/features/shell/desktop/backendState"
import { addressClosed } from "@/platform/ws/addressClosed"
import { SILENCE_MS, watchKind } from "@/platform/ws/serverChanges/feed"
import { FIRST_LOOK_MS, NEXT_LOOK_MS } from "@/platform/ws/serverSilent"

class FakeSocket extends EventTarget {
  static last = null
  constructor() {
    super()
    FakeSocket.last = this
  }
  send() {}
  close() {}
}

const server = { answers: true }
const subscriber = { watching() {}, changed() {}, down() {} }
const pass = (ms) => vi.advanceTimersByTimeAsync(ms)
const show = (value) => {
  Object.defineProperty(document, "visibilityState", { configurable: true, value })
  document.dispatchEvent(new Event("visibilitychange"))
}

let bar
let unwatch
beforeEach(async () => {
  localStorage.clear()
  setActivePinia(createPinia())
  server.answers = true
  vi.stubGlobal("WebSocket", FakeSocket)
  vi.stubGlobal("fetch", async () => {
    if (!server.answers) throw new TypeError("Failed to fetch")
    return { ok: false, status: 401, json: async () => ({}) }
  })
  vi.useFakeTimers()
  show("visible")
  bar = mount(ServerSilentBar)
  unwatch = watchKind("node", subscriber)
  await pass(0)
  FakeSocket.last.onopen()
})
afterEach(async () => {
  unwatch()
  await pass(0)
  bar.unmount()
  addressClosed.value = false
  backendState.value = ""
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

it("speaks when KT stops answering and is quiet when it answers again", async () => {
  server.answers = false
  FakeSocket.last.onclose()
  await pass(FIRST_LOOK_MS)
  expect(bar.text()).toContain("KT does not answer")
  // Another bar says more about it.
  backendState.value = "restarting"
  await pass(0)
  expect(bar.text()).toBe("")
  backendState.value = ""
  server.answers = true
  await pass(NEXT_LOOK_MS)
  expect(bar.text()).toBe("")
})

it("speaks soon after the device lost its network, and is quiet at once when it is back", async () => {
  const network = (onLine) => {
    vi.stubGlobal("navigator", { ...navigator, onLine })
    window.dispatchEvent(new Event(onLine ? "online" : "offline"))
  }
  server.answers = false
  network(false)
  await pass(FIRST_LOOK_MS)
  expect(bar.text()).toContain("KT does not answer")
  server.answers = true
  network(true)
  await pass(0)
  expect(bar.text()).toBe("")
  // KT on this computer needs no network.
  network(false)
  await pass(FIRST_LOOK_MS)
  expect(bar.text()).toBe("")
})

it("does not speak of a socket that is lost while KT answers", async () => {
  FakeSocket.last.onclose()
  await pass(FIRST_LOOK_MS + NEXT_LOOK_MS)
  expect(bar.text()).toBe("")
})

it("asks a hidden page's server nothing, and looks anew when the page is seen", async () => {
  server.answers = false
  FakeSocket.last.onclose()
  await pass(FIRST_LOOK_MS)
  show("hidden")
  await pass(NEXT_LOOK_MS)
  expect(bar.text()).toBe("")
  show("visible")
  FakeSocket.last.onclose()
  await pass(FIRST_LOOK_MS)
  expect(bar.text()).toContain("KT does not answer")
})

it("finds out that a connection which stays open carries nothing any more", async () => {
  server.answers = false
  await pass(SILENCE_MS - 1000)
  expect(bar.text()).toBe("")
  await pass(1000 + FIRST_LOOK_MS)
  expect(bar.text()).toContain("KT does not answer")
})
