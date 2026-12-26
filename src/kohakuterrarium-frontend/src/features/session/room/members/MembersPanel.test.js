import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

import MembersPanel from "@/features/session/room/members/MembersPanel.vue"

vi.mock("@/features/session/room/members/MemberList.vue", () => ({
  default: { template: "<div />" },
}))
vi.mock("@/features/session/model/sessionContext", () => ({
  useSessionV2: () => ({ chat: {}, instance: { value: {} }, sessionId: { value: "g1" } }),
}))
vi.mock("@/features/chat/room/useRoomMembers", () => ({
  useRoomMembers: () => ({ about: { value: "" } }),
}))

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
})

const open = (props = {}) => mount(MembersPanel, { props: { channel: "plans", ...props } })
const panel = (wrapper) => wrapper.get("[data-test=channel-members]").element

it("is as wide as its left edge is dragged, also the next time, and a double click resets it", async () => {
  const wrapper = open()
  expect(panel(wrapper).style.width).toBe("240px")
  panel(wrapper).getBoundingClientRect = () => ({ left: 760, right: 1000 })
  const grip = wrapper.get("[data-test=channel-members-grip]")
  await grip.trigger("pointerdown", { pointerId: 1 })
  document.dispatchEvent(
    new PointerEvent("pointermove", { pointerId: 1, clientX: 650, bubbles: true }),
  )
  document.dispatchEvent(new PointerEvent("pointerup", { pointerId: 1, bubbles: true }))
  await wrapper.vm.$nextTick()
  expect(panel(wrapper).style.width).toBe("350px")

  expect(panel(open()).style.width).toBe("350px")
  await grip.trigger("dblclick")
  expect(panel(wrapper).style.width).toBe("240px")
})
