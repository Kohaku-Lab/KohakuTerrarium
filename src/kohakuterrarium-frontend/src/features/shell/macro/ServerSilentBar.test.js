import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

import ServerSilentBar from "./ServerSilentBar.vue"
import { backendState } from "@/features/shell/desktop/backendState"
import { addressClosed } from "@/platform/ws/addressClosed"
import { registerUnsaved } from "@/platform/pageVersion/unsavedWork"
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

const server = { answers: true, wants: "" }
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
  server.wants = ""
  vi.stubGlobal("WebSocket", FakeSocket)
  vi.stubGlobal("fetch", async () => {
    if (!server.answers) throw new TypeError("Failed to fetch")
    const headers = new Headers({ "X-Auth-Required": server.wants })
    return { ok: false, status: 401, headers, json: async () => ({}) }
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

it("says how to go on once KT was started again and lets the page in no more", async () => {
  // Fault: every socket was refused for ever and the page looked as if all was well.
  server.wants = "launch"
  FakeSocket.last.onclose()
  await pass(FIRST_LOOK_MS)
  expect(bar.text()).toContain("KT was started again")
  expect(bar.text()).toContain("kt web")
  expect(bar.find("[data-test=page-again]").exists()).toBe(false)
  // `kt web` lets this browser in again: the page goes on by itself.
  const refused = FakeSocket.last
  refused.onclose()
  server.wants = ""
  await pass(NEXT_LOOK_MS)
  expect(bar.text()).toBe("")
  expect(FakeSocket.last).not.toBe(refused)

  // The shell of an app loads its window anew, after a word about what that loses.
  const shell = { works: false, open_page_again: async () => shell.works }
  vi.stubGlobal("pywebview", { api: shell })
  const stop = registerUnsaved("form", () => true)
  server.wants = "launch"
  FakeSocket.last.onclose()
  await pass(FIRST_LOOK_MS)
  expect(bar.text()).not.toContain("kt web")
  const again = () => bar.find("[data-test=page-again]")
  await again().trigger("click")
  expect(bar.text()).toContain("text in a form")
  await again().trigger("click")
  await pass(0)
  expect(bar.text()).toContain("Close this window")
  stop()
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
