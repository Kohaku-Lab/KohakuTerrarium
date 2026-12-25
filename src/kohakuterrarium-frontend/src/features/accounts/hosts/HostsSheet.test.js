/** The server pages, used as a person does: list, add, edit and remove. */

import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import HostsSheet from "@/features/accounts/hosts/HostsSheet.vue"
import { _resetConnectIntentForTests } from "@/features/accounts/hosts/useConnectIntent"
import http from "@/platform/api/client"
import { useAuthStore } from "@/platform/hosts/auth"
import { useHostsStore } from "@/platform/hosts/hosts"
import { stubServers } from "@/platform/hosts/testing/fakeServers"

const ANN = { id: 1, username: "ann" }
const FAR = "http://10.0.0.2:8001"
let page

const at = (test) => document.querySelector(`[data-test="${test}"]`)
const input = (test) => document.querySelector(`input[data-test="${test}"]`)
const texts = () => document.body.textContent
async function click(test) {
  // Vue ignores a click in the same millisecond in which its listener was added.
  await new Promise((done) => setTimeout(done, 2))
  at(test).click()
  await flushPromises()
}
async function enter(test, value) {
  input(test).value = value
  input(test).dispatchEvent(new Event("input"))
  await flushPromises()
}
async function submit(test) {
  at(test)
    .closest("form")
    .dispatchEvent(new Event("submit", { cancelable: true }))
  await flushPromises()
}
async function open() {
  page = mount(HostsSheet, { attachTo: document.body })
  await flushPromises()
}

beforeEach(() => {
  localStorage.clear()
  delete window.__KT_PENDING_CONNECT_URI
  _resetConnectIntentForTests()
  setActivePinia(createPinia())
})
afterEach(() => {
  page?.unmount()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe("the list", () => {
  it("shows every server with its answer and user, and uses the one tapped", async () => {
    stubServers({ "": { name: "desk" }, [FAR]: { accounts: "required", users: { b: ANN } } })
    const hosts = useHostsStore()
    const id = hosts.addHost({ name: "Far", url: FAR, userToken: "b" })
    const gone = hosts.addHost({ name: "Gone", url: "http://10.0.0.3" })
    await open()
    expect(at("host-page").textContent).toContain("desk")
    expect(at("host-page").querySelector("[aria-current=true]")).not.toBeNull()
    expect(at(`host-${id}`).textContent).toContain("Connected · ann")
    expect(at(`host-${gone}`).textContent).toContain("No answer")
    at(`host-${id}`).querySelector("[data-test=host-use]").click()
    await flushPromises()
    expect(hosts.activeHostId).toBe(id)
    expect(page.emitted("close")).toHaveLength(1)
  })
})

describe("a server that does not know this website", () => {
  const pages = () => ({ code: "ABCDEFGH", key: "k", answer: "allowed" })

  it("takes the code of its link, and saves the key with the server", async () => {
    stubServers({ [FAR]: { name: "studio", pages: pages() } })
    const uri = `ktconnect://10.0.0.2:8001?scheme=http&code=ABCDEFGH`
    window.location.hash = `#connect=${encodeURIComponent(uri)}`
    await open()
    await vi.waitFor(() => expect(at("host-save")).not.toBeNull())
    expect(window.location.hash).toBe("")
    expect(input("host-name").value).toBe("studio")
    await submit("host-save")
    const [saved] = useHostsStore().hosts
    expect(saved).toMatchObject({ url: FAR, pageKey: "k", token: "" })
  })

  it("asks again in its own page after it forgot the key, and is told when it is removed", async () => {
    const fetch = stubServers({ [FAR]: { pages: pages() } })
    const hosts = useHostsStore()
    const id = hosts.addHost({ name: "Far", url: FAR, pageKey: "old" })
    await open()
    await vi.waitFor(() => expect(at(`host-${id}`).textContent).toContain("Does not know"))
    at(`host-${id}`).querySelector("[data-test=host-edit]").click()
    await flushPromises()
    await enter("page-code", "ABCDEFGH")
    await submit("page-code")
    await vi.waitFor(() => expect(hosts.hosts[0].pageKey).toBe("k"))
    await click("host-remove")
    await click("host-remove-yes")
    const left = fetch.mock.calls.find(([url]) => url.endsWith("/self/leave"))
    expect(left[0]).toBe(`${FAR}/api/remote-access/self/leave`)
    expect(left[1].headers["X-KT-Page-Key"]).toBe("k")
  })
})

describe("adding", () => {
  it("asks for token, login and name in turn, and saves nothing before the end", async () => {
    stubServers({ [FAR]: { token: "t", accounts: "required", name: "studio", users: { b: ANN } } })
    vi.spyOn(http, "post").mockResolvedValue({ data: { token: "b", user: ANN } })
    const hosts = useHostsStore()
    await open()
    await click("hosts-add")
    await enter("host-address", "10.0.0.2:8001")
    await submit("host-address")
    await enter("host-token", "wrong")
    await submit("host-token")
    expect(at("host-token-error").textContent).toContain("not right")
    await enter("host-token", "t")
    await submit("host-token")
    await enter("login-username", "ann")
    await enter("login-password", "pw")
    await submit("login-username")
    expect(http.post.mock.calls[0][0]).toBe(`${FAR}/api/auth/login`)
    expect(input("host-name").value).toBe("studio")
    expect(hosts.hosts).toEqual([])
    await submit("host-name")
    expect(hosts.activeHost).toMatchObject({
      name: "studio",
      url: FAR,
      token: "t",
      userToken: "b",
      currentUser: ANN,
    })
    expect(page.emitted("close")).toHaveLength(1)
  })

  it("says what is wrong with an address and saves nothing", async () => {
    const other = { ok: true, status: 200, json: async () => ({}) }
    stubServers({ "http://10.0.0.9:80": { reply: () => other } })
    await open()
    await click("hosts-add")
    for (const [address, words] of [
      ["two words", "neither an address"],
      [window.location.host, "already comes from that server"],
      ["http://10.0.0.8", "Nothing answers"],
    ]) {
      await enter("host-address", address)
      await submit("host-address")
      expect(at("host-problem").textContent).toContain(words)
    }
    expect(useHostsStore().hosts).toEqual([])
    expect(input("host-name")).toBeNull()
  })

  it("takes a link from outside without showing its token", async () => {
    stubServers({ [FAR]: { token: "secret-t", name: "studio" } })
    await open()
    window.__KT_PENDING_CONNECT_URI = "ktconnect://10.0.0.2:8001/?token=secret-t"
    window.dispatchEvent(new Event("kt-connect-uri"))
    await flushPromises()
    expect(window.__KT_PENDING_CONNECT_URI).toBeUndefined()
    expect(input("host-address").value).toBe("10.0.0.2:8001")
    expect(document.body.innerHTML).not.toContain("secret-t")
    await submit("host-name")
    expect(useHostsStore().activeHost.token).toBe("secret-t")
  })

  it("asks for the current token when the one of the link has changed", async () => {
    stubServers({ [FAR]: { token: "new" } })
    await open()
    window.__KT_PENDING_CONNECT_URI = "ktconnect://10.0.0.2:8001/?token=old"
    window.dispatchEvent(new Event("kt-connect-uri"))
    await flushPromises()
    expect(at("host-problem").textContent).toContain("no longer right")
    expect(input("host-token")).not.toBeNull()
  })
})

describe("editing", () => {
  it("changes the page's own token once it is right, and shows no saved one", async () => {
    stubServers({ "": { token: "new-t", admin: "a" } })
    const hosts = useHostsStore()
    hosts.updateHost(null, { token: "old-t" })
    await open()
    await click("host-edit")
    expect(at("host-token-row").textContent).toContain("The saved token is not right")
    expect(document.body.innerHTML).not.toContain("old-t")
    expect(input("host-name")).toBeNull()
    await click("host-token-change")
    await enter("host-token", "nope")
    await submit("host-token")
    expect(hosts.loginHost.token).toBe("old-t")
    await enter("host-token", "new-t")
    await submit("host-token")
    expect(hosts.loginHost.token).toBe("new-t")
    expect(useAuthStore().gate).toBe("")
    await click("host-admin-token-change")
    await enter("host-admin-token", "x")
    await submit("host-admin-token")
    expect(hosts.loginHost.adminToken).toBe("")
    await enter("host-admin-token", "a")
    await submit("host-admin-token")
    expect(hosts.loginHost.adminToken).toBe("a")
  })

  it("asks for tokens only where the server has one", async () => {
    stubServers({ "": {} })
    await open()
    await click("host-edit")
    expect([at("host-token-row"), at("host-admin-token-row"), at("host-account")]).toEqual([
      null,
      null,
      null,
    ])
    expect(at("host-remove")).toBeNull()
  })

  it("renames, logs out and removes another server", async () => {
    stubServers({ [FAR]: { accounts: "optional", users: { b: ANN } } })
    vi.spyOn(http, "post").mockResolvedValue({ data: {} })
    const hosts = useHostsStore()
    const id = hosts.addHost({ name: "Far", url: FAR, userToken: "b" })
    await open()
    at(`host-${id}`).querySelector("[data-test=host-edit]").click()
    await flushPromises()
    await enter("host-name", "Near")
    await submit("host-name")
    expect(hosts.hosts[0].name).toBe("Near")
    await click("host-logout")
    expect(hosts.hosts[0].userToken).toBe("")
    expect(texts()).toContain("Not logged in")
    await click("host-remove")
    expect(hosts.hosts).toHaveLength(1)
    await click("host-remove-yes")
    expect(hosts.hosts).toEqual([])
    expect(at("hosts-add")).not.toBeNull()
  })
})
