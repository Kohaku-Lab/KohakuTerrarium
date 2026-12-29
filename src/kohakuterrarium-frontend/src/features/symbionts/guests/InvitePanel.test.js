import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import InvitePanel from "@/features/symbionts/guests/InvitePanel.vue"
import { symbiontsAPI } from "@/features/symbionts/api"
import { useTabsStore } from "@/state/tabs/tabs"
import { guestsAPI } from "@/features/symbionts/guests/guestsApi"
import { copyText } from "@/platform/clipboard/clipboard"

vi.mock("@/features/symbionts/api", () => ({
  symbiontsAPI: { list: vi.fn(), invite: vi.fn(), end: vi.fn() },
}))
vi.mock("@/platform/clipboard/clipboard", () => ({ copyText: vi.fn(async () => {}) }))
vi.mock("@/features/symbionts/guests/guestsApi", async (original) => ({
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
    return {
      code: "aa-bb",
      text: "Join:\n\nkt-link join aa-bb\n",
      guest_id: "guest_1",
      privileged,
      expires_at: 1000,
    }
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
  it("gives the text for the agent with the rights that were picked", async () => {
    const wrapper = await open()
    await by(wrapper, "invite-privileged").setValue()
    await by(wrapper, "invite-create").trigger("click")
    await flushPromises()
    const at = window.location.origin
    expect(by(wrapper, "invite-made").text()).toContain("put the address at which it reaches KT")
    expect(guestsAPI.invite).toHaveBeenCalledWith("g1", { privileged: true, at })
    expect(by(wrapper, "invite-text").text()).toBe("Join:\n\nkt-link join aa-bb")
    await by(wrapper, "invite-copy").trigger("click")
    await flushPromises()
    expect(copyText).toHaveBeenCalledWith("Join:\n\nkt-link join aa-bb\n")
    expect(by(wrapper, "invite-copy").text()).toBe("Copied")
    // KT has an address open, which the text names by itself.
    const there = "https://kt.example.com"
    guestsAPI.invite.mockResolvedValueOnce({
      code: "c",
      text: "Join",
      there,
      guest_id: "guest_1",
      expires_at: 1000,
    })
    await by(wrapper, "invite-create").trigger("click")
    await flushPromises()
    expect(by(wrapper, "invite-made").text()).toContain(there)
    expect(by(wrapper, "invite-made").text()).not.toContain("put the address")
    wrapper.unmount()
  })

  it("keeps the text when a list that was asked for before comes after it", async () => {
    const wrapper = await open()
    let answer
    guestsAPI.list.mockReturnValueOnce(new Promise((resolve) => (answer = resolve)))
    await vi.advanceTimersByTimeAsync(3000)
    await by(wrapper, "invite-create").trigger("click")
    answer({ guests: [], invitations: [] })
    await flushPromises()
    expect(by(wrapper, "invite-text").exists()).toBe(true)
    wrapper.unmount()
  })

  it("makes the next one while the list is still asked for", async () => {
    const wrapper = await open()
    guestsAPI.list.mockReturnValue(new Promise(() => {}))
    await by(wrapper, "invite-create").trigger("click")
    await flushPromises()
    await by(wrapper, "invite-create").trigger("click")
    expect(guestsAPI.invite).toHaveBeenCalledTimes(2)
    wrapper.unmount()
  })

  it("starts with the rights of a normal creature", async () => {
    const wrapper = await open()
    await by(wrapper, "invite-create").trigger("click")
    expect(guestsAPI.invite).toHaveBeenCalledWith(
      "g1",
      expect.objectContaining({ privileged: false }),
    )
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
    await by(wrapper, "invite-talk").trigger("click")
    expect(wrapper.emitted("talk")[0][0].name).toBe("claude")
    await by(wrapper, "invite-remove-claude").trigger("click")
    await flushPromises()
    expect(by(wrapper, "invite-joined").exists()).toBe(false)
    expect(guestsAPI.remove).toHaveBeenCalledWith("g1", "guest_1")
    expect(by(wrapper, "invite-list").exists()).toBe(false)
    wrapper.unmount()
  })

  it("invites to the whole KT without a session", async () => {
    let symbionts = []
    symbiontsAPI.list.mockImplementation(async () => ({
      symbionts,
      invitations: [{ guest_id: "s1" }],
    }))
    symbiontsAPI.invite.mockResolvedValue({
      code: "cc-dd",
      text: "kt-link join cc-dd\n",
      guest_id: "s1",
      expires_at: 1000,
    })
    const wrapper = mount(InvitePanel)
    await flushPromises()
    expect(wrapper.findAll('input[type="radio"]')).toHaveLength(0)
    await by(wrapper, "invite-create").trigger("click")
    await flushPromises()
    expect(by(wrapper, "invite-text").text()).toContain("kt-link join cc-dd")
    expect(guestsAPI.list).not.toHaveBeenCalled()

    symbionts = [
      { id: "s1", name: "claude", here: true, left: null },
      { id: "s0", name: "codex", here: false, left: 5 },
    ]
    await vi.advanceTimersByTimeAsync(3000)
    expect(by(wrapper, "invite-remove-codex").exists()).toBe(false)
    const tabs = useTabsStore()
    tabs.openTab = vi.fn()
    await by(wrapper, "invite-open-codex").trigger("click")
    expect(tabs.openTab).toHaveBeenCalledWith({
      kind: "symbiont",
      id: "symbiont:s0",
      name: "codex",
    })
    expect(wrapper.emitted("opened")).toHaveLength(1)
    await by(wrapper, "invite-remove-claude").trigger("click")
    expect(symbiontsAPI.end).toHaveBeenCalledWith("s1")
    wrapper.unmount()
  })

  it.each([
    ["no such machine", "no such machine"],
    [
      { code: "not_running", message: "in the words of the server" },
      "This session is not running.",
    ],
  ])("says why an invitation failed", async (detail, said) => {
    guestsAPI.invite.mockRejectedValue({ response: { data: { detail } } })
    const wrapper = await open()
    await by(wrapper, "invite-create").trigger("click")
    await flushPromises()
    expect(wrapper.find('[role="alert"]').text()).toBe(said)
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
