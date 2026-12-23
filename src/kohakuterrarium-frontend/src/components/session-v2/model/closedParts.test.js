import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

const { connect } = vi.hoisted(() => ({ connect: vi.fn() }))

vi.mock("@/composables/useDensity", async () => {
  const { ref } = await import("vue")
  return { useDensity: () => ({ isCompact: ref(false), isExpansive: ref(false) }) }
})
vi.mock("@/composables/useLogStream", async () => {
  const { ref } = await import("vue")
  return {
    useLogStream: () => ({
      lines: ref([]),
      connected: ref(false),
      connect,
      disconnect: vi.fn(),
      clear: vi.fn(),
    }),
  }
})
vi.mock("@/components/session-v2/side/terminal/XtermHost.vue", () => ({
  default: { props: ["path"], template: "<div data-test='xterm' />" },
}))

import DebugTab from "@/components/session-v2/debug/DebugTab.vue"
import { mountInSession } from "@/components/session-v2/phone/phoneHost"
import TerminalSide from "@/components/session-v2/side/TerminalSide.vue"
import { useAccessStore } from "@/stores/access"

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  connect.mockClear()
})

describe("parts of a session a limited account is without", () => {
  it("shows no logs and opens no log socket", async () => {
    useAccessStore().limited = true
    const { wrapper, ctx } = mountInSession(DebugTab, { tab: "debug" })
    ctx.debugView.value = "logs"
    await flushPromises()
    expect(wrapper.find("[data-test='v2-debug-view-logs']").exists()).toBe(false)
    expect(wrapper.find("[data-test='v2-debug-view-events']").attributes("aria-selected")).toBe(
      "true",
    )
    expect(connect).not.toHaveBeenCalled()
  })

  it("says so where a terminal was left open", async () => {
    useAccessStore().limited = true
    const { wrapper } = mountInSession(TerminalSide)
    expect(wrapper.find("[data-test='xterm']").exists()).toBe(false)
    expect(wrapper.text()).toContain("has no terminal")
    useAccessStore().limited = false
    await flushPromises()
    expect(wrapper.find("[data-test='xterm']").exists()).toBe(true)
  })
})
