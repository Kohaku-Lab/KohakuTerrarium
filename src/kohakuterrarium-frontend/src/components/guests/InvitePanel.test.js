import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import InvitePanel from "@/components/guests/InvitePanel.vue"
import { guestsAPI } from "@/utils/guestsApi"

vi.mock("@/utils/guestsApi", async (original) => ({
  ...(await original()),
  guestsAPI: { list: vi.fn(), invite: vi.fn(), remove: vi.fn() },
}))

const by = (wrapper, id) => wrapper.find(`[data-test="${id}"]`)
let listed

beforeEach(() => {
  vi.useFakeTimers()
  setActivePinia(createPinia())
  listed = { guests: [], invitations: [] }
  guestsAPI.list.mockReset().mockImplementation(async () => listed)
  guestsAPI.invite.mockReset().mockImplementation(async (_sid, { privileged }) => {
    listed = { guests: [], invitations: [{ guest_id: "guest_1", privileged }] }
    return { code: "aa-bb", guest_id: "guest_1", privileged, expires_at: 1000 }
  })
  guestsAPI.remove.mockReset().mockImplementation(async () => {
    listed = { guests: [], invitations: [] }
  })
})
afterEach(() => vi.useRealTimers())

async function open() {
  const wrapper = mount(InvitePanel, { props: { sessionId: "g1" } })
  await flushPromises()
  return wrapper
}

describe("InvitePanel", () => {
  it("gives the line for the agent with the rights that were picked", async () => {
    const wrapper = await open()
    await by(wrapper, "invite-privileged").setValue()
    await by(wrapper, "invite-create").trigger("click")
    await flushPromises()
    expect(guestsAPI.invite).toHaveBeenCalledWith("g1", { privileged: true })
    expect(by(wrapper, "invite-line").text()).toContain("kt-link join aa-bb")
    await by(wrapper, "invite-python").trigger("click")
    const lines = wrapper.findAll('[data-test="invite-line"]').map((line) => line.text())
    expect(lines[0]).toContain("/api/link/kt-link.py")
    expect(lines[1]).toContain("python kt-link.py join aa-bb --at ")
    wrapper.unmount()
  })

  it("starts with the rights of a normal creature", async () => {
    const wrapper = await open()
    await by(wrapper, "invite-create").trigger("click")
    expect(guestsAPI.invite).toHaveBeenCalledWith("g1", { privileged: false })
    wrapper.unmount()
  })

  it("shows who joined, puts the used code away and takes a guest out", async () => {
    const wrapper = await open()
    await by(wrapper, "invite-create").trigger("click")
    await flushPromises()
    listed = { guests: [{ guest_id: "guest_1", name: "claude", here: true }], invitations: [] }
    await vi.advanceTimersByTimeAsync(3000)
    expect(by(wrapper, "invite-made").exists()).toBe(false)
    expect(by(wrapper, "invite-list").text()).toContain("claude")
    expect(wrapper.emitted("changed")).toHaveLength(1)
    await by(wrapper, "invite-remove-claude").trigger("click")
    await flushPromises()
    expect(guestsAPI.remove).toHaveBeenCalledWith("g1", "guest_1")
    expect(by(wrapper, "invite-list").exists()).toBe(false)
    wrapper.unmount()
  })

  it("says why an invitation failed", async () => {
    guestsAPI.invite.mockRejectedValue({ response: { data: { detail: "session is not open" } } })
    const wrapper = await open()
    await by(wrapper, "invite-create").trigger("click")
    await flushPromises()
    expect(wrapper.find('[role="alert"]').text()).toBe("session is not open")
    wrapper.unmount()
  })

  it("stops asking once it is closed, also in the middle of a request", async () => {
    const wrapper = await open()
    let answer
    guestsAPI.list.mockImplementation(() => new Promise((resolve) => (answer = resolve)))
    await vi.advanceTimersByTimeAsync(3000)
    wrapper.unmount()
    answer(listed)
    await vi.advanceTimersByTimeAsync(10000)
    expect(guestsAPI.list).toHaveBeenCalledTimes(2)
  })
})
