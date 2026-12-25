import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { UNDO_MS } from "@/state/attention/deleteWithUndo"
import ToastCenter from "@/features/attention/ToastCenter.vue"
import InvitePanel from "@/features/symbionts/guests/InvitePanel.vue"
import { symbiontsAPI } from "@/features/symbionts/api"
import { useForget } from "@/features/symbionts/store/useForget"

vi.mock("@/features/symbionts/api", () => ({ symbiontsAPI: { list: vi.fn(), forget: vi.fn() } }))

const LEFT = { id: "s1", name: "claude", left: 5, here: false }
let toasts, panel

beforeEach(async () => {
  vi.useFakeTimers()
  setActivePinia(createPinia())
  symbiontsAPI.list.mockReset().mockResolvedValue({ symbionts: [LEFT], invitations: [] })
  symbiontsAPI.forget.mockReset().mockResolvedValue()
  toasts = mount(ToastCenter)
  panel = mount(InvitePanel)
  await flushPromises()
})
afterEach(() => {
  toasts.unmount()
  panel.unmount()
  vi.useRealTimers()
})

const listed = () => panel.text().includes("claude")

describe("useForget", () => {
  it("takes the row away at once and brings it back on undo, with nothing deleted", async () => {
    const back = vi.fn()
    expect(listed()).toBe(true)
    useForget()(LEFT, back)
    await flushPromises()
    expect(listed()).toBe(false)
    expect(toasts.text()).toContain("claude")
    await toasts.find('[data-test="toast-action"]').trigger("click")
    expect(listed()).toBe(true)
    expect(back).toHaveBeenCalledTimes(1)
    expect(toasts.text()).toBe("")
    await vi.advanceTimersByTimeAsync(UNDO_MS * 2)
    expect(symbiontsAPI.forget).not.toHaveBeenCalled()
  })

  it("deletes once when asked twice, and the row stays away", async () => {
    const forget = useForget()
    forget(LEFT)
    forget(LEFT)
    await vi.advanceTimersByTimeAsync(UNDO_MS)
    expect(symbiontsAPI.forget).toHaveBeenCalledTimes(1)
    expect(toasts.find('[data-test="toast-action"]').exists()).toBe(false)
    expect(listed()).toBe(false)
  })

  it("brings the row back and says why when the server does not delete it", async () => {
    symbiontsAPI.forget.mockRejectedValue({ response: { data: { detail: "it is here again" } } })
    useForget()(LEFT)
    await vi.advanceTimersByTimeAsync(UNDO_MS)
    await flushPromises()
    expect(listed()).toBe(true)
    expect(toasts.text()).toContain("it is here again")
  })
})
