/**
 * SecurityPane tests — renders the masked host/admin token status and
 * drives live rotation (confirm -> rotate -> one-time plaintext shown).
 * The store-level host-record sync is covered by features/accounts/store/admin.test.js.
 */

import { flushPromises, mount } from "@vue/test-utils"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { createPinia, setActivePinia } from "pinia"
import { ElMessage, ElMessageBox } from "element-plus"

vi.mock("@/features/accounts/store/authApi", () => {
  const authApi = {
    listUsers: vi.fn(async () => []),
    tokenStatus: vi.fn(),
    rotateHostToken: vi.fn(),
    rotateAdminToken: vi.fn(),
    setContact: vi.fn(),
  }
  return { authApi, default: authApi }
})

import SecurityPane from "./SecurityPane.vue"
import { authApi } from "@/features/accounts/store/authApi"
import { useAuthStore } from "@/platform/hosts/auth"
import { _resetHostsStorageForTests } from "@/platform/hosts/hosts"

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
  authApi.tokenStatus.mockReset().mockResolvedValue({
    host_token: { enabled: true, tail: "abc123" },
    admin_token: { enabled: false, tail: "" },
  })
  authApi.rotateHostToken.mockReset()
  authApi.rotateAdminToken.mockReset()
  vi.spyOn(ElMessage, "success").mockImplementation(() => {})
  vi.spyOn(ElMessage, "error").mockImplementation(() => {})
})

afterEach(() => {
  document.body.innerHTML = ""
  vi.restoreAllMocks()
})

it("keeps the line that says whom to ask", async () => {
  const auth = useAuthStore()
  auth.capabilitiesByHost = { _same_origin: { contact: "Ann" } }
  authApi.setContact.mockResolvedValue({ contact: "Ann, room 4" })
  vi.spyOn(auth, "check").mockImplementation(async () => {
    auth.capabilitiesByHost = { _same_origin: { contact: "Ann, room 4" } }
  })
  const wrapper = await mountPane()
  const [field, save] = ["text", "save"].map((part) => wrapper.get(`[data-test=contact-${part}]`))
  expect(field.element.value).toBe("Ann")
  expect(save.element.disabled).toBe(true)
  await field.setValue("Ann,  room 4")
  await wrapper.get("[data-test=contact]").trigger("submit")
  await flushPromises()
  expect(authApi.setContact).toHaveBeenCalledWith("Ann,  room 4")
  expect(field.element.value).toBe("Ann, room 4")
})

async function mountPane() {
  const wrapper = mount(SecurityPane, { attachTo: document.body, global: { plugins: [pinia] } })
  await flushPromises()
  return wrapper
}

function buttonByText(wrapper, text) {
  return wrapper.findAll("button").find((b) => b.text().includes(text))
}

describe("SecurityPane — rotation", () => {
  it("rotates the host token and shows the new value once", async () => {
    authApi.rotateHostToken.mockResolvedValueOnce({ token: "NEWHOST123", field: "host_token" })
    vi.spyOn(ElMessageBox, "confirm").mockResolvedValue("confirm")
    const wrapper = await mountPane()
    await buttonByText(wrapper, "Rotate server token").trigger("click")
    await flushPromises()
    expect(authApi.rotateHostToken).toHaveBeenCalled()
    expect(wrapper.text()).toContain("NEWHOST123")
  })

  it("says of a token that is off that it turns it on, and does not when dismissed", async () => {
    const confirm = vi.spyOn(ElMessageBox, "confirm").mockRejectedValue("cancel")
    const wrapper = await mountPane()
    expect(buttonByText(wrapper, "Rotate admin token")).toBeUndefined()
    await buttonByText(wrapper, "Turn on").trigger("click")
    await flushPromises()
    expect(confirm.mock.calls[0][0]).toContain("Turn on the admin token")
    expect(authApi.rotateAdminToken).not.toHaveBeenCalled()
  })
})
