import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

const server = vi.hoisted(() => ({ people: ["mira"], got: [], down: false, away: "" }))
vi.mock("@/platform/api/api", () => ({
  default: {
    post: vi.fn(async (url, { to }) => {
      if (server.down) throw { response: { status: 500, data: { detail: "disk full" } } }
      if (!server.people.includes(to))
        throw { response: { status: 404, data: { detail: { error: "no_such_person" } } } }
      server.got.push([url, to])
      return { data: { to, away: server.away } }
    }),
  },
}))

import { ElMessage } from "element-plus"

import { canGive, givePearl, giveSession } from "@/features/accounts/people/giveCopy"
import { useAuthStore } from "@/platform/hosts/auth"

const t = (key, values) => [key, ...Object.values(values || {})].join(" ")
const box = () => document.querySelector(".el-message-box")
const press = async (kind) => {
  box().querySelector(`.el-message-box__btns .el-button${kind}`).click()
  await flushPromises()
}
async function type(name) {
  const field = box().querySelector("input")
  field.value = name
  field.dispatchEvent(new Event("input"))
  await flushPromises()
}

beforeEach(() => {
  setActivePinia(createPinia())
  Object.assign(server, { got: [], down: false, away: "" })
  vi.spyOn(ElMessage, "success").mockImplementation(() => {})
})
afterEach(() => {
  document.body.innerHTML = ""
  vi.restoreAllMocks()
})

it("asks again for a name nobody has, and says who has the copy", async () => {
  const given = giveSession(t, "my session")
  await flushPromises()
  await type("mirra")
  await press("--primary")
  expect(box().textContent).toContain("give.nobody mirra")
  server.down = true
  await type("mira")
  await press("--primary")
  expect(box().textContent).toContain("disk full")
  server.down = false
  await type(" mira ")
  await press("--primary")
  expect(await given).toBe(true)
  expect(server.got).toEqual([["/sessions/my%20session/give", "mira"]])
  expect(ElMessage.success).toHaveBeenCalledWith("give.done mira")
})

it("says which machine kept its pictures", async () => {
  const warned = vi.spyOn(ElMessage, "warning").mockImplementation(() => {})
  server.away = "greenhouse"
  const given = giveSession(t, "garden")
  await flushPromises()
  await type("mira")
  await press("--primary")
  expect(await given).toBe(true)
  expect(warned.mock.calls[0][0].message).toBe("give.done mira give.away greenhouse")
  expect(ElMessage.success).not.toHaveBeenCalled()
})

it("gives nothing when the user goes away", async () => {
  const find = vi.fn()
  const given = givePearl(t, find)
  await flushPromises()
  await press(":not(.el-button--primary)")
  expect(await given).toBe(false)
  expect(find).not.toHaveBeenCalled()
})

it("is offered only to somebody with an account", () => {
  expect(canGive()).toBe(false)
  const auth = useAuthStore()
  auth.capabilitiesByHost = { _same_origin: { multi_user: { enabled: true } } }
  expect(canGive()).toBe(false)
  auth.sameOriginUser = { id: 2, username: "tom" }
  expect(canGive()).toBe(true)
})
