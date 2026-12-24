import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

const users = vi.hoisted(() => vi.fn())
vi.mock("@/features/accounts/store/authApi", () => ({ authApi: { listUsers: users } }))
const joining = vi.hoisted(() => ({ read: vi.fn(), token: vi.fn() }))
vi.mock("@/features/settings/lab/joining/api", () => ({ joiningAPI: joining }))

import JoinCommand from "./JoinCommand.vue"
import { useJoiningStore } from "@/features/settings/lab/joining/joining"
import { useAuthStore } from "@/platform/hosts/auth"

const CODES = { 1: "of-the-operator", 2: "of-alice" }

beforeEach(() => {
  setActivePinia(createPinia())
  joining.token.mockImplementation(async (account = 1) => CODES[account])
  users.mockResolvedValue([
    { id: 1, username: "operator", is_active: true },
    { id: 2, username: "alice", is_active: true },
    { id: 3, username: "gone", is_active: false },
  ])
})

async function open({ admin }) {
  const auth = useAuthStore()
  auth.currentUser = { id: 1, username: "operator" }
  vi.spyOn(auth, "isAdmin", "get").mockReturnValue(admin)
  const store = useJoiningStore()
  store.status = { state: "open", address: "ws://192.168.1.20:8100", port: 8100 }
  await store.prepare()
  const slot = { template: "<div><slot /></div>" }
  const choice = { props: ["value"], template: "<option :value='value' />" }
  const choices = { emits: ["change"], template: "<div><slot /></div>" }
  const wrapper = mount(JoinCommand, {
    props: { modelValue: false },
    global: {
      stubs: {
        ElDialog: slot,
        ElCheckbox: true,
        ElInput: true,
        ElSelect: choices,
        ElOption: choice,
      },
    },
  })
  await wrapper.setProps({ modelValue: true })
  await flushPromises()
  return wrapper
}
const code = (wrapper) => /--token=(\S+)/.exec(wrapper.find("pre").text())?.[1]

it("writes the command for the machine of the account that was chosen", async () => {
  const wrapper = await open({ admin: true })
  expect(code(wrapper)).toBe("of-the-operator")
  expect(wrapper.findAll("option")).toHaveLength(2)
  await wrapper.findComponent("[data-test='join-account']").vm.$emit("change", 2)
  wrapper.vm.$.setupState.account = 2
  await wrapper.findComponent("[data-test='join-account']").vm.$emit("change", 2)
  await flushPromises()
  expect(code(wrapper)).toBe("of-alice")
})

it("asks nobody for accounts where there is no administrator", async () => {
  const wrapper = await open({ admin: false })
  expect(code(wrapper)).toBe("of-the-operator")
  expect(wrapper.find("[data-test='join-account']").exists()).toBe(false)
})
