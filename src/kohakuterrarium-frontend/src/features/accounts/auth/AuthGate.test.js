import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

import AuthGate from "@/features/accounts/auth/AuthGate.vue"
import { HOSTS_KEY, useHostsStore } from "@/platform/hosts/hosts"
import { useAuthStore } from "@/platform/hosts/auth"
import { SERVER_BACK } from "@/platform/pageVersion/pageVersion"
import { stubServers } from "@/platform/hosts/testing/fakeServers"
import { _resetTouchHistoryForTests } from "@/platform/navigation/touchHistory"
import { reloadAnyway } from "@/platform/pageVersion/unsavedWork"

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
  _resetTouchHistoryForTests()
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

it("asks again who is there once the server is back, as accounts may be off by then", async () => {
  const servers = { "": { accounts: "required", users: { cookie: { id: 2, username: "ben" } } } }
  stubServers(servers)
  await open()
  expect(useAuthStore().currentUser.username).toBe("ben")
  servers[""] = {}
  window.dispatchEvent(new Event(SERVER_BACK))
  await flushPromises()
  expect(useAuthStore().currentUser).toBe(null)
  expect(useAuthStore().multiUserEnabled).toBe(false)
  expect(card().exists()).toBe(false)
})

it("keeps the question and what is typed while one look at the server gets no answer", async () => {
  stubServers({ "": { accounts: "required" } })
  await open()
  await page.find("[data-test=login-username]").setValue("mira")
  await page.find("[data-test=login-password]").setValue("what was it")
  stubServers({})
  await useAuthStore().check()
  await flushPromises()
  expect(reload).not.toHaveBeenCalled()
  expect(card().find("[data-test=login-username]").element.value).toBe("mira")
  expect(card().find("[data-test=login-password]").element.value).toBe("what was it")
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

it("begins again when another page of the browser logged out", async () => {
  stubServers({ "": {} })
  await open()
  const forgotten = JSON.stringify({ host: "", at: Date.now() })
  const event = { key: "kt.unsent.forgotten", newValue: forgotten }
  window.dispatchEvent(new StorageEvent("storage", event))
  expect(reload).toHaveBeenCalledOnce()
})

it("takes no login on a page that is about to load again after a logout", async () => {
  stubServers({ "": { accounts: "required", users: { cookie: { id: 2, username: "ben" } } } })
  await open()
  vi.useFakeTimers()
  await useAuthStore().logout()
  reloadAnyway()
  await vi.dynamicImportSettled()
  await flushPromises()
  expect(reload).toHaveBeenCalledOnce()
  expect(card().exists()).toBe(true)
  expect(page.find("[data-test=login-pane]").exists()).toBe(false)
  // The load came to nothing, as without a line.
  await vi.advanceTimersByTimeAsync(30_000)
  expect(page.find("[data-test=login-pane]").exists()).toBe(true)
})

it("says that it makes an account while it does", async () => {
  stubServers({ "": { accounts: "required" } })
  await open()
  const login = card().attributes("aria-label")
  await page.find("[data-test=login-toggle]").trigger("click")
  expect(card().attributes("aria-label")).toContain("Create an account")
  await page.find("[data-test=login-toggle]").trigger("click")
  expect(card().attributes("aria-label")).toBe(login)
})

it("names the command to somebody who may not make the first administrator", async () => {
  stubServers({ "": { accounts: "required", firstAdmin: "ask" } })
  await open()
  expect(card().get("[data-test=command]").text()).toBe("kt admin users add NAME --role admin")
  expect(card().find("[data-test=login-first-admin]").exists()).toBe(false)
  expect(card().find("[data-test=command-home]").exists()).toBe(false)
  stubServers({ "": { accounts: "required", firstAdmin: "ask", ownHome: true } })
  await useAuthStore().check()
  await flushPromises()
  expect(card().get("[data-test=command]").text()).toBe(
    "kt admin users add NAME --role admin --home-dir FOLDER",
  )
  expect(card().find("[data-test=command-home]").exists()).toBe(true)
  stubServers({ "": { accounts: "required", firstAdmin: "make" } })
  await useAuthStore().check()
  await flushPromises()
  expect(card().find("[data-test=command]").exists()).toBe(false)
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

it("asks for the code where the server does not know this website, and goes on when allowed", async () => {
  vi.useFakeTimers()
  const pages = { code: "ABCD-EFGH", key: "k", answer: "waiting" }
  stubServers({ "": {}, "http://far": { pages } })
  const hosts = useHostsStore()
  const id = hosts.addHost({ name: "Far", url: "http://far" })
  hosts.setActive(id)
  await open()
  expect(card().attributes("data-test")).toBe("gate-page")
  expect(card().text()).toContain("Allow another page")
  await giveToken("WRONG")
  expect(card().find("[data-test=page-code-error]").exists()).toBe(true)
  await giveToken(" ABCD-EFGH ")
  expect(card().get("[data-test=page-number]").text()).toBe("4821")
  pages.answer = "allowed"
  await vi.advanceTimersByTimeAsync(1500)
  await flushPromises()
  expect(hosts.hosts[0].pageKey).toBe("k")
  expect(card().exists()).toBe(false)
  _resetTouchHistoryForTests() // The page has loaded again.

  // Removed at the server: the question is back, and so is the field for the code.
  pages.key = "other"
  useAuthStore().notePageRefused()
  await flushPromises()
  expect(card().find("[data-test=page-code]").exists()).toBe(true)
})

it("says when the page is refused, and does not wait for a key that does not work", async () => {
  vi.useFakeTimers()
  const pages = { code: "C", key: "k", answer: "refused" }
  stubServers({ "": {}, "http://far": { pages } })
  const hosts = useHostsStore()
  hosts.setActive(hosts.addHost({ name: "Far", url: "http://far" }))
  await open()
  await giveToken("C")
  await flushPromises()
  expect(card().find("[data-test=page-number]").exists()).toBe(false)
  expect(card().get("[data-test=page-code-error]").text()).not.toBe("")
  pages.answer = "allowed"
  await giveToken("C")
  _resetTouchHistoryForTests()
  pages.key = "changed"
  hosts.updateHost(hosts.activeHostId, { pageKey: "" })
  await useAuthStore().check()
  await vi.advanceTimersByTimeAsync(4000)
  await flushPromises()
  expect(card().find("[data-test=page-code]").exists()).toBe(true)
})

it("begins the page again when another server is chosen", async () => {
  stubServers({ "": {}, "http://far": {} })
  const hosts = useHostsStore()
  const far = hosts.addHost({ name: "Far", url: "http://far" })
  await open()
  expect(reload).not.toHaveBeenCalled()
  hosts.setActive(far)
  await flushPromises()
  expect(reload).toHaveBeenCalledTimes(1)
})

it("shows nothing of the last account to the next one, and all of it to the same one", async () => {
  const [ann, bob] = [
    { id: 1, username: "ann" },
    { id: 2, username: "bob" },
  ]
  stubServers({ "": { accounts: "required", users: { a: ann, b: bob } } })
  const hosts = useHostsStore()
  const signIn = async (user) => {
    useAuthStore().sameOriginUser = user
    await flushPromises()
  }
  await open()
  await signIn(ann)
  localStorage.setItem("kt.tabs.state", '{"tabs":[]}')
  localStorage.setItem("kt.newSession.draft", "a secret plan")
  localStorage.setItem("kt.chat.draft.s1.alice", "another one")
  await signIn(null)
  await signIn(ann)
  expect(reload).not.toHaveBeenCalled()
  expect(localStorage.getItem("kt.newSession.draft")).toBe("a secret plan")
  await signIn(null)
  await signIn(bob)
  expect(reload).toHaveBeenCalledTimes(1)
  expect(localStorage.getItem("kt.newSession.draft")).toBeNull()
  expect(localStorage.getItem("kt.chat.draft.s1.alice")).toBeNull()
  expect(localStorage.getItem("kt.tabs.state")).toBeNull()
  expect(hosts.isSameOrigin).toBe(true)
})
