/** What an account may do is one choice: when it is made, in an invitation, and later. */

import { flushPromises, mount } from "@vue/test-utils"
import { ElMessage } from "element-plus"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/platform/api/api", () => ({
  default: { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn() },
}))

import AccountReach from "@/features/accounts/admin/AccountReach.vue"
import InvitationsPane from "@/features/accounts/admin/InvitationsPane.vue"
import UsersPane from "@/features/accounts/admin/UsersPane.vue"
import { SUPPORTED_LOCALES } from "@/platform/i18n/locale"
import api from "@/platform/api/api"
import words from "@/platform/i18n/locales/accounts/kinds"

const user = (id, username, more) => ({ id, username, role: "user", is_active: true, ...more })
const USERS = [
  user(1, "root", { role: "admin", kind: "limited", folders: [] }),
  user(2, "tess", { kind: "trusted", folders: [] }),
  user(3, "ann", { kind: "limited", folders: ["/srv/team", "laptop: /code"] }),
  user(4, "old", {}),
]

let wrapper
const find = (selector) => {
  const element = document.querySelector(selector)
  expect(element, selector).not.toBeNull()
  return element
}
const click = async (selector) => {
  find(selector).click()
  await flushPromises()
}
const button = (text) =>
  [...document.querySelectorAll(".el-dialog button")].find((b) => b.textContent.trim() === text)
const type = async (selector, text) => {
  const field = find(selector)
  field.value = text
  field.dispatchEvent(new Event("input"))
  await flushPromises()
}

async function open(component) {
  wrapper = mount(component, { attachTo: document.body })
  await flushPromises()
}

beforeEach(() => {
  localStorage.clear()
  setActivePinia(createPinia())
  for (const call of Object.values(api)) call.mockReset()
  api.get.mockImplementation(async (url) => ({
    data: url.endsWith("/users") ? { users: USERS } : { invitations: [] },
  }))
  api.post.mockResolvedValue({ data: { user: {}, token: "t" } })
  api.patch.mockResolvedValue({ data: { user: {} } })
  vi.spyOn(ElMessage, "success").mockImplementation(() => {})
})

afterEach(() => {
  wrapper.unmount()
  document.body.innerHTML = ""
  vi.restoreAllMocks()
})

describe("a new account", () => {
  async function fill() {
    await open(UsersPane)
    await wrapper.findAll("button").at(1).trigger("click")
    await flushPromises()
    await type(".el-dialog input[type='text']", "new")
    await type(".el-dialog input[type='password']", "secret")
  }

  it("is trusted, with what that means beside the choice", async () => {
    await fill()
    expect(find("[data-test='kind-trusted']").checked).toBe(true)
    expect(find("[data-test='kind-choice']").textContent).toContain(
      "the account can read everything on this host",
    )
    expect(document.querySelector("[data-test='kind-folders']")).toBeNull()
    button("Create user").click()
    await flushPromises()
    expect(api.post).toHaveBeenCalledWith("/auth/users", {
      username: "new",
      password: "secret",
      role: "user",
      kind: "trusted",
      folders: [],
    })
  })

  it("is limited to the folders that are named", async () => {
    await fill()
    await click("[data-test='kind-limited']")
    await type("textarea", "/srv/team\n\n laptop: /code ")
    button("Create user").click()
    await flushPromises()
    expect(api.post.mock.calls[0][1]).toMatchObject({
      kind: "limited",
      folders: ["/srv/team", "laptop: /code"],
    })
  })
})

it("an invitation carries the choice", async () => {
  await open(InvitationsPane)
  await wrapper.findAll("button").at(1).trigger("click")
  await flushPromises()
  await click("[data-test='kind-limited']")
  button("Create invitation").click()
  await flushPromises()
  expect(api.post).toHaveBeenCalledWith("/auth/invitations", {
    role: "user",
    kind: "limited",
    folders: [],
  })
})

describe("the account list", () => {
  it("says for each account what it may do", async () => {
    await open(UsersPane)
    const said = (name) => find(`[data-test='kind-edit-${name}']`).textContent
    expect(said("tess")).toContain("Trusted")
    expect(said("old")).toContain("Trusted")
    expect(said("ann")).toContain("Limited")
    for (const folder of ["own work folder", "/srv/team", "laptop: /code"])
      expect(said("ann")).toContain(folder)
    expect(document.querySelector("[data-test='kind-edit-root']")).toBeNull()
  })

  it("changes it, and says what happens to the creatures", async () => {
    await open(UsersPane)
    await click("[data-test='kind-edit-tess']")
    expect(document.querySelector("[data-test='kind-effect']")).toBeNull()
    await click("[data-test='kind-limited']")
    expect(find("[data-test='kind-effect']").textContent).toContain("running creatures stop")
    await click("[data-test='kind-save']")
    expect(api.patch).toHaveBeenCalledWith("/auth/users/2", { kind: "limited", folders: [] })
    expect(ElMessage.success).toHaveBeenCalled()
  })

  it("keeps the dialog open with the reason when the host refuses a folder", async () => {
    api.patch.mockRejectedValue({ response: { data: { detail: "Not a folder: x" } } })
    await open(UsersPane)
    await click("[data-test='kind-edit-ann']")
    await click("[data-test='kind-save']")
    expect(find(".el-dialog [role='alert']").textContent).toBe("Not a folder: x")
  })
})

it("the security page lists who can read everything and who is limited", async () => {
  await open(AccountReach)
  const [everything, limited] = wrapper.findAll("ul").map((list) => list.text())
  for (const name of ["root", "tess", "old"]) expect(everything).toContain(name)
  expect(everything).not.toContain("ann")
  expect(limited).toContain("ann")
})

it.each(SUPPORTED_LOCALES)("has every word in %s", (locale) => {
  expect(Object.keys(words[locale])).toEqual(Object.keys(words.en))
})
