import axios from "axios"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { createPinia, setActivePinia } from "pinia"

import { _resetHostsStorageForTests, useHostsStore } from "./hosts.js"
import { useAuthStore } from "./auth.js"
import { stubServers } from "@/platform/hosts/testing/fakeServers"

// Auth store talks to the backend via raw axios calls (not the shared
// ``api`` instance) so the login flow avoids feedback loops with the
// interceptor.  Mock axios per test so we can
// drive the flow deterministically.
vi.mock("axios", () => ({
  default: {
    get: vi.fn(),
    post: vi.fn(),
  },
}))

let storage

beforeEach(() => {
  storage = new Map()
  vi.stubGlobal("localStorage", {
    getItem: (key) => (storage.has(key) ? storage.get(key) : null),
    setItem: (key, value) => storage.set(key, String(value)),
    removeItem: (key) => storage.delete(key),
    clear: () => storage.clear(),
  })
  _resetHostsStorageForTests()
  setActivePinia(createPinia())
  axios.get.mockReset()
  axios.post.mockReset()
})

describe("auth store — login flow", () => {
  it("remote host: sends client_kind=api + stores bearer + user", async () => {
    const hosts = useHostsStore()
    const id = hosts.addHost({ name: "Home", url: "http://kt", token: "h" })
    hosts.setActive(id)
    axios.post.mockResolvedValueOnce({
      data: {
        user: { id: 1, username: "alice", role: "user" },
        token: "bearer-xyz",
        expires_at: "2030-01-01",
      },
    })
    const auth = useAuthStore()
    await auth.login({ username: "alice", password: "pwd" })
    expect(axios.post).toHaveBeenCalledTimes(1)
    const [url, body, cfg] = axios.post.mock.calls[0]
    expect(url).toBe("http://kt/api/auth/login")
    expect(body).toEqual({
      username: "alice",
      password: "pwd",
      client_kind: "api",
    })
    // L2 token is sent on its dedicated header even during login.
    expect(cfg.headers["X-KT-Host-Token"]).toBe("h")
    expect(hosts.activeHost.userToken).toBe("bearer-xyz")
    expect(hosts.activeHost.currentUser.username).toBe("alice")
  })

  it("same-origin: sends client_kind=browser + withCredentials", async () => {
    axios.post.mockResolvedValueOnce({
      data: { user: { id: 1, username: "alice" }, expires_at: "2030-01-01" },
    })
    const auth = useAuthStore()
    await auth.login({ username: "alice", password: "pwd" })
    const [url, body, cfg] = axios.post.mock.calls[0]
    expect(url).toBe("/api/auth/login")
    expect(body.client_kind).toBe("browser")
    expect(cfg.withCredentials).toBe(true)
  })

  it("resolves a pending login prompt on success", async () => {
    const hosts = useHostsStore()
    const id = hosts.addHost({ name: "X", url: "http://kt" })
    hosts.setActive(id)
    axios.post.mockResolvedValueOnce({
      data: {
        user: { id: 1, username: "alice" },
        token: "t",
        expires_at: "2030",
      },
    })
    const auth = useAuthStore()
    const pending = auth.requestLogin()
    await auth.login({ username: "alice", password: "x" })
    await expect(pending).resolves.toBeUndefined()
    expect(auth.pendingLoginPrompt).toBeNull()
  })
})

describe("auth store — logout", () => {
  it("clears local session even when backend call fails", async () => {
    const hosts = useHostsStore()
    const id = hosts.addHost({ name: "X", url: "http://kt" })
    hosts.setActive(id)
    hosts.setUserSession(id, {
      userToken: "t",
      user: { id: 1, username: "alice" },
    })
    axios.post.mockRejectedValueOnce(new Error("backend offline"))
    const auth = useAuthStore()
    await auth.logout()
    expect(hosts.activeHost.userToken).toBe("")
    expect(hosts.activeHost.currentUser).toBeNull()
  })
})

describe("auth store — login prompt", () => {
  it("requestLogin coalesces concurrent calls into one slot", async () => {
    const auth = useAuthStore()
    const p1 = auth.requestLogin()
    const p2 = auth.requestLogin()
    expect(auth.pendingLoginPrompt).not.toBeNull()
    auth.resolveLoginPrompt()
    const results = await Promise.all([p1, p2])
    expect(results).toEqual([undefined, undefined])
    expect(auth.pendingLoginPrompt).toBeNull()
  })

  it("learns that accounts are new to the server from the first refusal", async () => {
    const auth = useAuthStore()
    stubServers({ "": { accounts: "required" } })
    auth.requestLogin().catch(() => {})
    await vi.waitFor(() => expect(auth.multiUserEnabled).toBe(true))
  })

  it("rejectLoginPrompt rejects the awaiter (interceptor won't hang)", async () => {
    const auth = useAuthStore()
    const p = auth.requestLogin()
    auth.rejectLoginPrompt()
    await expect(p).rejects.toThrow(/cancelled/)
    expect(auth.pendingLoginPrompt).toBeNull()
  })
})

describe("auth store — admin prompt", () => {
  it("requestAdminToken coalesces concurrent calls", async () => {
    // Pinia proxies state-stored objects, so promise identity (===)
    // doesn't survive — verify coalescing functionally: both calls
    // resolve to the same value at the same moment, and only one
    // pendingAdminPrompt slot ever exists.
    const auth = useAuthStore()
    const p1 = auth.requestAdminToken()
    const p2 = auth.requestAdminToken()
    expect(auth.pendingAdminPrompt).not.toBeNull()
    auth.resolveAdminPrompt()
    const results = await Promise.all([p1, p2])
    expect(results).toEqual([undefined, undefined])
    expect(auth.pendingAdminPrompt).toBeNull()
  })

  it("resolveAdminPrompt resolves the awaiter", async () => {
    const auth = useAuthStore()
    const p = auth.requestAdminToken()
    auth.resolveAdminPrompt()
    await expect(p).resolves.toBeUndefined()
    expect(auth.pendingAdminPrompt).toBeNull()
  })

  it("rejectAdminPrompt rejects with a cancel error", async () => {
    const auth = useAuthStore()
    const p = auth.requestAdminToken()
    auth.rejectAdminPrompt()
    await expect(p).rejects.toThrow(/cancelled/)
  })

  it("setAdminToken writes through to the active host", () => {
    const hosts = useHostsStore()
    const id = hosts.addHost({ name: "X", url: "http://kt" })
    hosts.setActive(id)
    const auth = useAuthStore()
    auth.setAdminToken("admin-secret")
    expect(hosts.activeHost.adminToken).toBe("admin-secret")
  })
})

describe("auth store — check", () => {
  const ANN = { id: 1, username: "ann", role: "admin" }
  function remote(fields) {
    const hosts = useHostsStore()
    const id = hosts.addHost({ name: "X", url: "http://kt", ...fields })
    hosts.setActive(id)
    return hosts
  }

  it("learns what the page's own server has and who the cookie logs in", async () => {
    const fetch = stubServers({
      "": { accounts: "required", admin: "a", users: { cookie: ANN } },
    })
    const auth = useAuthStore()
    await auth.check()
    expect(fetch.mock.calls[0][0]).toBe("/api/auth/capabilities")
    expect([auth.ready, auth.gate, auth.isAdmin]).toEqual([true, "", true])
    expect([auth.multiUserMode, auth.registrationMode]).toEqual(["required", "open"])
    expect([auth.adminTokenEnabled, auth.hostTokenEnabled]).toEqual([true, false])
    stubServers({})
    await auth.check()
    expect([auth.currentUser.username, auth.multiUserMode, auth.gate]).toEqual([
      "ann",
      "required",
      "",
    ])
    stubServers({ "": { accounts: "required" } })
    await auth.check()
    expect([auth.currentUser, auth.gate]).toEqual([null, "login"])
  })

  it("keeps the user of another server up to date and drops an ended login", async () => {
    const hosts = remote({ token: "h", userToken: "b" })
    stubServers({ "http://kt": { token: "h", accounts: "optional", users: { b: ANN } } })
    const auth = useAuthStore()
    await auth.check()
    expect(hosts.activeHost).toMatchObject({ userToken: "b", currentUser: ANN })
    stubServers({ "http://kt": { token: "h", accounts: "optional" } })
    await auth.check()
    expect(hosts.activeHost).toMatchObject({ userToken: "", currentUser: null })
    expect(auth.gate).toBe("")
  })

  it("closes the page of another server that does not answer, not of its own", async () => {
    stubServers({})
    const auth = useAuthStore()
    await auth.check()
    expect(auth.gate).toBe("")
    const hosts = remote({})
    await auth.check()
    expect(auth.gate).toBe("unreachable")
    hosts.setActive(null)
    expect(auth.gate).toBe("")
  })

  it("saves a token of the page's own server only when it is right, then lets requests go on", async () => {
    stubServers({ "": { token: "t" } })
    const hosts = useHostsStore()
    const auth = useAuthStore()
    const waiting = auth.requestHostToken("")
    expect(auth.gate).toBe("token")
    await auth.check()
    expect(auth.gate).toBe("token")
    expect(await auth.submitHostToken("x")).toMatchObject({ status: "token", wrong: true })
    expect(hosts.loginHost.token).toBe("")
    await auth.submitHostToken("t")
    await expect(waiting).resolves.toBeUndefined()
    expect([auth.gate, hosts.loginHost.token]).toEqual(["", "t"])
    // A request sent before the token was saved goes out again at once.
    await expect(auth.requestHostToken("")).resolves.toBeUndefined()
    expect(auth.gate).toBe("")
  })

  it("gives up the requests that wait for a token when another server is chosen", async () => {
    stubServers({ "": { token: "t" }, "http://kt": {} })
    const auth = useAuthStore()
    const waiting = auth.requestHostToken("")
    remote({})
    await auth.check()
    await expect(waiting).rejects.toThrow(/cancelled/)
  })

  it("keeps an admin token unless the server says it is wrong", async () => {
    stubServers({ "": { admin: "a" } })
    const auth = useAuthStore()
    expect(await auth.submitAdminToken("x")).toBe(false)
    expect(useHostsStore().loginHost.adminToken).toBe("")
    expect(await auth.submitAdminToken("a")).toBe(true)
    expect(useHostsStore().loginHost.adminToken).toBe("a")
  })

  it("logs in to a server that is not the active one without opening this one", async () => {
    const hosts = useHostsStore()
    const id = hosts.addHost({ name: "X", url: "http://kt" })
    axios.post.mockResolvedValue({ data: { user: ANN, token: "b" } })
    stubServers({ "": { accounts: "required" } })
    const auth = useAuthStore()
    await auth.check()
    await auth.login({ username: "ann", password: "x", host: hosts.hosts[0] })
    expect(hosts.hosts[0]).toMatchObject({ id, userToken: "b" })
    expect(auth.gate).toBe("login")
    await auth.login({ username: "ann", password: "x", host: { url: "http://new", token: "n" } })
    expect(axios.post.mock.calls[1][0]).toBe("http://new/api/auth/login")
    expect(axios.post.mock.calls[1][2].headers).toEqual({ "X-KT-Host-Token": "n" })
    expect(auth.gate).toBe("login")
    await auth.logout(hosts.hosts[0])
    expect(hosts.hosts[0].userToken).toBe("")
  })
})

describe("auth store — identity of the page's own server", () => {
  it("login stores same-origin identity in the runtime store", async () => {
    axios.post.mockResolvedValueOnce({
      data: { user: { id: 1, username: "alice", role: "admin" }, expires_at: "2030" },
    })
    const auth = useAuthStore()
    await auth.login({ username: "alice", password: "x" })
    expect(auth.sameOriginUser.username).toBe("alice")
  })

  it("logout clears same-origin identity", async () => {
    axios.post.mockResolvedValueOnce({ data: { status: "logged_out" } })
    const auth = useAuthStore()
    auth.sameOriginUser = { id: 1, username: "alice", role: "admin" }
    await auth.logout()
    expect(auth.sameOriginUser).toBeNull()
    // Same-origin logout posts to the relative path with credentials.
    const [url, , cfg] = axios.post.mock.calls[0]
    expect(url).toBe("/api/auth/logout")
    expect(cfg.withCredentials).toBe(true)
  })
})

describe("auth store: what an account may change", () => {
  function host(multiUser, user, adminToken = "") {
    const auth = useAuthStore()
    auth.capabilitiesByHost = {
      _same_origin: {
        multi_user: { enabled: multiUser, mode: "optional", registration: "invite_only" },
      },
    }
    auth.sameOriginUser = user
    useHostsStore().page = { ...useHostsStore().page, adminToken }
    return auth
  }

  it("lets everybody change a host without accounts, else only its administrators", () => {
    expect(host(false, null).mayChangeHost).toBe(true)
    expect(host(true, null).mayChangeHost).toBe(false)
    expect(host(true, { role: "user" }).mayChangeHost).toBe(false)
    expect(host(true, { role: "admin" }).mayChangeHost).toBe(true)
    expect(host(true, { role: "user" }, "secret").mayChangeHost).toBe(true)
  })

  it("asks for the new account of an invitation link only when nobody is signed in", async () => {
    const auth = host(true, { role: "user" })
    auth.invitation = "code"
    await auth.openInvitation()
    expect(auth.pendingLoginPrompt).toBeNull()
    auth.sameOriginUser = null
    const asked = auth.openInvitation()
    expect(auth.pendingLoginPrompt).not.toBeNull()
    auth.rejectLoginPrompt()
    await expect(asked).resolves.toBeUndefined()
  })
})
