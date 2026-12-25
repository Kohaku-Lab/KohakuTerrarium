import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

import AdminTokenModal from "@/features/accounts/auth/AdminTokenModal.vue"
import LoginPromptModal from "@/features/accounts/auth/LoginPromptModal.vue"
import http from "@/platform/api/client"
import { useAuthStore } from "@/platform/hosts/auth"
import { useHostsStore } from "@/platform/hosts/hosts"
import { stubServers } from "@/platform/hosts/testing/fakeServers"

let page
const at = (test) => document.querySelector(`[data-test="${test}"]`)
function open(component) {
  page = mount(component, { attachTo: document.body })
}
async function enter(test, value) {
  const input = document.querySelector(`input[data-test="${test}"]`)
  input.value = value
  input.dispatchEvent(new Event("input"))
  await flushPromises()
}
async function submit() {
  document.querySelector("form").dispatchEvent(new Event("submit", { cancelable: true }))
  await flushPromises()
}

beforeEach(() => {
  localStorage.clear()
  setActivePinia(createPinia())
})
afterEach(() => {
  page.unmount()
  vi.useRealTimers()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

it("lets the waiting request go on after the login, and says when it is wrong", async () => {
  const waiting = useAuthStore().requestLogin()
  open(LoginPromptModal)
  await enter("login-username", "ann")
  await enter("login-password", "x")
  const post = vi.spyOn(http, "post").mockRejectedValueOnce({ response: { status: 401 } })
  await submit()
  expect(at("login-error").textContent).toContain("not right")
  post.mockResolvedValueOnce({ data: { user: { username: "ann" } } })
  await submit()
  await expect(waiting).resolves.toBeUndefined()
})

it("asks a server again that was too slow to say it has no administrator", async () => {
  vi.useFakeTimers()
  stubServers({})
  const auth = useAuthStore()
  auth.requestLogin().catch(() => {})
  open(LoginPromptModal)
  await flushPromises()
  expect(auth.gate).toBe("")
  stubServers({ "": { accounts: "required", firstAdmin: "make" } })
  await vi.advanceTimersByTimeAsync(5000)
  await flushPromises()
  expect([auth.gate, auth.firstAdmin]).toEqual(["login", "make"])
})

it("holds only the name with too many wrong passwords back, for as long as the server says", async () => {
  vi.useFakeTimers()
  useAuthStore().requestLogin()
  open(LoginPromptModal)
  await enter("login-username", "ann")
  await enter("login-password", "x")
  const refused = (status, detail) => ({ response: { status, data: { detail } } })
  const post = vi
    .spyOn(http, "post")
    .mockRejectedValueOnce(refused(401, { error: "invalid_credentials", wait_seconds: 5 }))
    .mockRejectedValueOnce(refused(429, { error: "login_wait", wait_seconds: 30 }))
  await submit()
  expect(at("login-wait").textContent).toContain("5")
  expect(at("login-submit").disabled).toBe(true)
  await enter("login-password", "right")
  expect(at("login-submit").disabled).toBe(true)
  await enter("login-username", "bob")
  expect(at("login-submit").disabled).toBe(false)
  await enter("login-username", "Ann")
  await vi.advanceTimersByTimeAsync(3000)
  expect(at("login-wait").textContent).toContain("2")
  await vi.advanceTimersByTimeAsync(3000)
  expect(at("login-wait")).toBeNull()
  await submit()
  expect(post).toHaveBeenCalledTimes(2)
  expect(at("login-wait").textContent).toContain("30")
  expect(at("login-error")).toBeNull()
})

it("gives the waiting request up when it is closed", async () => {
  const waiting = useAuthStore().requestLogin()
  open(LoginPromptModal)
  at("sheet-close").click()
  await expect(waiting).rejects.toThrow(/cancelled/)
})

it("keeps the admin token only when it is right", async () => {
  stubServers({ "": { admin: "a" } })
  const auth = useAuthStore()
  const waiting = auth.requestAdminToken()
  open(AdminTokenModal)
  await enter("admin-token", "x")
  await submit()
  expect(at("admin-token-error").textContent).toContain("not right")
  expect(auth.pendingAdminPrompt).not.toBeNull()
  await enter("admin-token", "a")
  await submit()
  await expect(waiting).resolves.toBeUndefined()
  expect(useHostsStore().loginHost.adminToken).toBe("a")
})

it("opens on the new account of an invitation link, without asking for the code", async () => {
  const auth = useAuthStore()
  auth.capabilitiesByHost = {
    _same_origin: { multi_user: { enabled: true, mode: "optional", registration: "invite_only" } },
  }
  auth.invitation = "code"
  const waiting = auth.requestLogin()
  open(LoginPromptModal)
  expect(at("login-invitation")).toBeNull()
  await enter("login-username", "bob")
  await enter("login-password", "x")
  const post = vi.spyOn(http, "post").mockResolvedValueOnce({ data: { user: { username: "bob" } } })
  await submit()
  expect(post.mock.calls[0][0]).toContain("/api/auth/register")
  expect(post.mock.calls[0][1]).toMatchObject({ username: "bob", invitation_token: "code" })
  expect(auth.invitation).toBe("")
  await waiting
})
