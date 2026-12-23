import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

import AuthGate from "@/components/auth/AuthGate.vue"
import { HOSTS_KEY, useHostsStore } from "@/stores/hosts"
import { useAuthStore } from "@/stores/auth"
import { stubServers } from "@/utils/hosts/testing/fakeServers"

const reload = vi.fn()
let page

const card = () => page.find('[data-test^="gate-"][role="dialog"]')
async function open() {
  page = mount(AuthGate, { attachTo: document.body, slots: { default: "<main>shell</main>" } })
  await flushPromises()
  await vi.dynamicImportSettled()
  await flushPromises()
}
async function giveToken(token) {
  await page.find("input").setValue(token)
  await page.find("form").trigger("submit")
  await flushPromises()
}

beforeEach(() => {
  localStorage.clear()
  reload.mockClear()
  setActivePinia(createPinia())
  vi.stubGlobal("location", {
    ...window.location,
    hostname: "localhost",
    origin: "http://localhost",
    reload,
  })
})
afterEach(() => {
  page.unmount()
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

it("leaves a page alone whose server wants nothing", async () => {
  stubServers({ "": {} })
  await open()
  expect(card().exists()).toBe(false)
  expect(page.text()).toBe("shell")
  expect(reload).not.toHaveBeenCalled()
})

it("asks for the token at the start and loads the page again with the right one", async () => {
  stubServers({ "": { token: "t" } })
  await open()
  expect(card().attributes("data-test")).toBe("gate-token")
  expect(page.find("main").element.parentElement.hasAttribute("inert")).toBe(true)
  await giveToken("x")
  expect(page.text()).toContain("not right")
  expect(reload).not.toHaveBeenCalled()
  await giveToken("t")
  expect(card().exists()).toBe(false)
  expect(reload).toHaveBeenCalledOnce()
})

it("goes on without loading again when the token changed while the page was in use", async () => {
  stubServers({ "": {} })
  await open()
  stubServers({ "": { token: "t" } })
  const waiting = useAuthStore().requestHostToken("")
  await flushPromises()
  await giveToken("t")
  await waiting
  expect(card().exists()).toBe(false)
  expect(reload).not.toHaveBeenCalled()
})

it("takes the token another window saved", async () => {
  stubServers({ "": { token: "t" } })
  await open()
  const saved = { schema: 2, hosts: [], activeHostId: null, page: { token: "t", adminToken: "" } }
  localStorage.setItem(HOSTS_KEY, JSON.stringify(saved))
  window.dispatchEvent(new StorageEvent("storage", { key: HOSTS_KEY }))
  await flushPromises()
  expect(card().exists()).toBe(false)
})

it("offers the way back from a server that is gone, and opens when it returns", async () => {
  vi.useFakeTimers()
  stubServers({ "": {} })
  const hosts = useHostsStore()
  hosts.setActive(hosts.addHost({ name: "Far", url: "http://far" }))
  await open()
  expect(card().attributes("data-test")).toBe("gate-unreachable")
  stubServers({ "": {}, "http://far": {} })
  await vi.advanceTimersByTimeAsync(5000)
  await flushPromises()
  expect(card().exists()).toBe(false)
  stubServers({ "": {} })
  await useAuthStore().check()
  await flushPromises()
  await page.find("[data-test=gate-home]").trigger("click")
  await flushPromises()
  expect(hosts.isSameOrigin).toBe(true)
  expect(card().exists()).toBe(false)
})
