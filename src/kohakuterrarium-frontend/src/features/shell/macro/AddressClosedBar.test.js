import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import { nextTick } from "vue"

import AddressClosedBar from "./AddressClosedBar.vue"
import { useHostsStore } from "@/platform/hosts/hosts"
import { addressClosed } from "@/platform/ws/addressClosed"
import { openSocket } from "@/platform/ws/wsUrl"

class FakeSocket extends EventTarget {
  constructor(url) {
    super()
    this.url = url
  }
  says(type, fields) {
    this.dispatchEvent(Object.assign(new Event(type), fields))
    return nextTick()
  }
}

const room = () => document.documentElement.style.getPropertyValue("--kt-top-bar")
let bar
beforeEach(() => {
  localStorage.clear()
  setActivePinia(createPinia())
  addressClosed.value = false
  vi.stubGlobal("WebSocket", FakeSocket)
  vi.spyOn(HTMLElement.prototype, "offsetHeight", "get").mockReturnValue(34)
  bar = mount(AddressClosedBar)
})
afterEach(() => {
  bar.unmount()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

it("says that the address was closed, until a socket opens again", async () => {
  const socket = openSocket("/ws/changes")
  // A connection that was only lost, a server that restarts, a removed device.
  for (const code of [1006, 1001, 4401]) await socket.says("close", { code })
  expect(bar.text()).toBe("")
  await socket.says("close", { code: 4410 })
  expect(bar.text()).toContain("This address was closed")
  expect(room()).toBe("34px")
  await openSocket("/ws/changes").says("close", { code: 1006 })
  expect(bar.text()).not.toBe("")
  await openSocket("/ws/changes").says("open")
  expect(bar.text()).toBe("")
  expect(room()).toBe("")
})

it("does not speak for another server", async () => {
  const hosts = useHostsStore()
  hosts.setActive(hosts.addHost({ name: "Far", url: "http://far" }))
  await openSocket("/ws/changes").says("close", { code: 4410 })
  expect(addressClosed.value).toBe(false)
  addressClosed.value = true
  await nextTick()
  expect(bar.text()).toBe("")
})
