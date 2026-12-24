import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

const reloadPage = vi.hoisted(() => vi.fn())
vi.mock("@/platform/pageVersion/reloadPage", () => ({ reloadPage }))
const authApi = vi.hoisted(() => ({
  readAccounts: vi.fn(),
  turnAccountsOn: vi.fn(),
  turnAccountsOff: vi.fn(),
}))
vi.mock("@/features/accounts/store/authApi", () => ({ authApi }))

import PeopleSwitch from "@/features/accounts/people/PeopleSwitch.vue"
import { useAuthStore } from "@/platform/hosts/auth"

const ADA = { id: 1, username: "ada", role: "admin" }

beforeEach(() => {
  setActivePinia(createPinia())
  vi.clearAllMocks()
})

async function show(status) {
  authApi.readAccounts.mockResolvedValue({ on: false, given: false, administrators: [], ...status })
  const page = mount(PeopleSwitch)
  await flushPromises()
  return page
}
const control = (page, name) => page.find(`[data-control="${name}"]`)

it("asks nobody for a login while the server changes, and has the new one afterwards", async () => {
  const page = await show()
  const auth = useAuthStore()
  let answer
  authApi.turnAccountsOn.mockReturnValue(new Promise((resolve) => (answer = resolve)))
  await control(page, "people.name").setValue(" ada ")
  await control(page, "people.password").setValue("secret")
  await page.get("form").trigger("submit")
  expect(authApi.turnAccountsOn).toHaveBeenCalledWith({
    username: "ada",
    password: "secret",
    client_kind: "browser",
  })
  let goesOn = false
  auth.requestLogin().then(() => (goesOn = true))
  await flushPromises()
  expect([auth.pendingLoginPrompt, auth.gate, goesOn]).toEqual([null, "", false])
  answer({ user: ADA })
  await flushPromises()
  expect([auth.currentUser, goesOn]).toEqual([ADA, true])
  expect(reloadPage).toHaveBeenCalledOnce()
})

it("says why it was refused, and can be tried again", async () => {
  const page = await show({ administrators: ["ada", "ben"] })
  expect(page.text()).toContain("ada")
  authApi.turnAccountsOn.mockRejectedValue({
    response: { status: 400, data: { detail: { error: "wrong_password" } } },
  })
  await control(page, "people.name").setValue("ada")
  await control(page, "people.password").setValue("a guess")
  await page.get("form").trigger("submit")
  await flushPromises()
  expect(page.get("[data-test=people-error]").text()).toBeTruthy()
  expect(reloadPage).not.toHaveBeenCalled()
  expect(control(page, "people.on").attributes("disabled")).toBeUndefined()
})

it.each([true, false])("offers no switch where the start of KT decides (%s)", async (on) => {
  const page = await show({ on, given: true })
  expect(page.find("[data-test=people-given]").exists()).toBe(true)
  expect(control(page, "people.on").exists() || control(page, "people.off").exists()).toBe(false)
})
