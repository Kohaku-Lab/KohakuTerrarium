/**
 * InvitationsPane tests — render the invitation list and drive the
 * inline revoke flow.  Creation (dialog) + the one-time-token display
 * share the pattern tested in AccountSection; the store create/revoke
 * actions are covered by features/accounts/store/admin.test.js.
 */

import { flushPromises, mount } from "@vue/test-utils"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { createPinia, setActivePinia } from "pinia"
import { ElMessage, ElMessageBox } from "element-plus"

vi.mock("@/features/accounts/store/authApi", () => {
  const authApi = {
    listInvitations: vi.fn(),
    createInvitation: vi.fn(),
    revokeInvitation: vi.fn(),
    inviteOnly: vi.fn(),
  }
  return { authApi, default: authApi }
})

import InvitationsPane from "./InvitationsPane.vue"
import { authApi } from "@/features/accounts/store/authApi"
import { useAuthStore } from "@/platform/hosts/auth"
import { _resetHostsStorageForTests, useHostsStore } from "@/platform/hosts/hosts"

let storage
let pinia

beforeEach(() => {
  storage = new Map()
  vi.stubGlobal("localStorage", {
    getItem: (key) => (storage.has(key) ? storage.get(key) : null),
    setItem: (key, value) => storage.set(key, String(value)),
    removeItem: (key) => storage.delete(key),
    clear: () => storage.clear(),
  })
  _resetHostsStorageForTests()
  pinia = createPinia()
  setActivePinia(pinia)
  authApi.listInvitations.mockReset()
  authApi.revokeInvitation.mockReset().mockResolvedValue({ status: "revoked" })
  vi.spyOn(ElMessage, "success").mockImplementation(() => {})
  vi.spyOn(ElMessage, "error").mockImplementation(() => {})
})

afterEach(() => {
  document.body.innerHTML = ""
  vi.restoreAllMocks()
})

async function mountWith(invitations) {
  authApi.listInvitations.mockResolvedValue(invitations)
  const wrapper = mount(InvitationsPane, { attachTo: document.body, global: { plugins: [pinia] } })
  await flushPromises()
  return wrapper
}

function buttonByText(wrapper, text) {
  return wrapper.findAll("button").find((b) => b.text().includes(text))
}

describe("InvitationsPane — render", () => {
  it("lists invitations", async () => {
    const wrapper = await mountWith([
      { id: 7, role: "admin", expires_at: null, created_at: null, created_by: 1 },
    ])
    expect(authApi.listInvitations).toHaveBeenCalled()
    expect(wrapper.text()).toContain("#7")
    expect(wrapper.text()).toContain("admin")
    expect(wrapper.text()).toContain("no expiry")
  })
})

describe("InvitationsPane — revoke", () => {
  it("revokes after confirmation", async () => {
    vi.spyOn(ElMessageBox, "confirm").mockResolvedValue("confirm")
    const wrapper = await mountWith([{ id: 7, role: "user", expires_at: null, created_at: null }])
    await buttonByText(wrapper, "Revoke").trigger("click")
    await flushPromises()
    expect(authApi.revokeInvitation).toHaveBeenCalledWith(7)
  })
})

describe("InvitationsPane: a new invitation", () => {
  async function create(registration) {
    useAuthStore().capabilitiesByHost = {
      _same_origin: { multi_user: { enabled: true, mode: "required", registration } },
    }
    authApi.createInvitation.mockResolvedValue({ id: 8, token: "a+b" })
    const wrapper = await mountWith([])
    await buttonByText(wrapper, "Create invitation").trigger("click")
    await flushPromises()
    const buttons = [...document.querySelectorAll(".el-dialog button")]
    buttons.find((b) => b.textContent.includes("Create invitation")).click()
    await flushPromises()
    return wrapper
  }

  it("is shown as a link, and says when only this computer can open it", async () => {
    const wrapper = await create("invite_only")
    expect(wrapper.find("code").text()).toBe(`${window.location.origin}/#invite=a%2Bb`)
    expect(wrapper.find('[data-test="link-only-here"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="invitations-closed"]').exists()).toBe(false)
  })

  it("carries the address of another server, and says when links do not work", async () => {
    const hosts = useHostsStore()
    hosts.setActive(hosts.addHost({ name: "K", url: "http://kt.lan:8001" }))
    const wrapper = await create("invite_only")
    expect(wrapper.find("code").text()).toBe("http://kt.lan:8001/#invite=a%2Bb")
    expect(wrapper.find('[data-test="link-only-here"]').exists()).toBe(false)
    hosts.setActive(null)
    useAuthStore().capabilitiesByHost = {
      _same_origin: { multi_user: { enabled: true, mode: "required", registration: "admin_only" } },
    }
    await flushPromises()
    expect(wrapper.find('[data-test="invitations-closed"]').exists()).toBe(true)
    // One press lets them work, and the page then says so by saying nothing.
    const auth = useAuthStore()
    const open = { multi_user: { enabled: true, mode: "required", registration: "invite_only" } }
    let mode = "admin_only"
    authApi.inviteOnly.mockImplementation(async () => (mode = "invite_only"))
    auth.check = vi.fn(async () => {
      if (mode === "invite_only") auth.capabilitiesByHost = { _same_origin: open }
    })
    await wrapper.get('[data-test="invitations-open"]').trigger("click")
    await flushPromises()
    expect(wrapper.find('[data-test="invitations-closed"]').exists()).toBe(false)
  })
})
