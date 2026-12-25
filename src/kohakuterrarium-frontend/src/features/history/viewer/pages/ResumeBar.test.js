import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

const messages = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn() }))
vi.mock("element-plus", () => ({ ElMessage: messages }))

import ResumeBar from "./ResumeBar.vue"
import { useConversationsStore } from "@/features/shell/store/conversations"
import { useInstancesStore } from "@/features/shell/store/instances"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"

let create
beforeEach(() => {
  setActivePinia(createPinia())
  vi.clearAllMocks()
  create = vi.spyOn(useTabsStore(), "createSession").mockResolvedValue("graph_1")
  vi.spyOn(useInstancesStore(), "fetchAll").mockResolvedValue()
})
const button = (w) => w.get('[data-test="viewer-resume"]')

it("resumes where the session last ran, and not before it knows where that is", async () => {
  const w = mount(ResumeBar, { props: { name: "saved", label: "Night work" } })
  expect(button(w).element.disabled).toBe(true)
  await w.setProps({ meta: { on_node: "desk" } })
  expect(button(w).text()).toBe("Resume")
  await button(w).trigger("click")
  await flushPromises()
  expect(create).toHaveBeenCalledWith({
    kind: "resume",
    sessionName: "saved",
    attachMode: "chat",
    onNode: "desk",
  })
  expect(messages.success).toHaveBeenCalledTimes(1)
})

it("opens the running one instead, and says why a resume failed", async () => {
  const conversations = useConversationsStore()
  conversations.rows = [{ saved_name: "saved", runtime_id: "g", is_live: true }]
  const openSurface = vi.spyOn(conversations, "openSurface").mockResolvedValue("g")
  const w = mount(ResumeBar, { props: { name: "saved", meta: {} } })
  expect(button(w).text()).toBe("Open")
  await button(w).trigger("click")
  await flushPromises()
  expect(openSurface).toHaveBeenCalledWith(expect.objectContaining({ runtime_id: "g" }), "chat")
  expect(create).not.toHaveBeenCalled()

  conversations.rows = []
  await w.vm.$nextTick()
  create.mockRejectedValueOnce({ response: { data: { detail: "file is locked" } } })
  await button(w).trigger("click")
  await flushPromises()
  expect(messages.error.mock.calls[0][0].message).toContain("file is locked")
  expect(button(w).element.disabled).toBe(false)
})
