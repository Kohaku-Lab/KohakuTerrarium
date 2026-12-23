import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { symbiontsAPI } from "@/features/symbionts/api"
import SymbiontRows from "@/features/symbionts/row/SymbiontRows.vue"
import { useSymbiontsStore } from "@/features/symbionts/store/symbionts"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"

vi.mock("@/features/symbionts/api", () => ({ symbiontsAPI: { list: vi.fn() } }))

const one = (values) => ({
  id: "s1",
  name: "claude",
  left: null,
  here: true,
  waiting: true,
  last_seen: 0,
  unread: 0,
  open_work: 0,
  ...values,
})

async function rows(symbionts, props = {}) {
  symbiontsAPI.list.mockResolvedValue({ symbionts, invitations: [] })
  const wrapper = mount(SymbiontRows, { props })
  await flushPromises()
  return wrapper
}

beforeEach(() => {
  setActivePinia(createPinia())
  symbiontsAPI.list.mockReset()
})

describe("SymbiontRows", () => {
  it.each([false, true])(
    "shows only those that are here and opens their page (touch %s)",
    async (touch) => {
      const wrapper = await rows(
        [one(), one({ id: "s2", name: "codex", here: false, waiting: false })],
        { touch },
      )
      expect(wrapper.findAll("button")).toHaveLength(1)
      const tabs = useTabsStore()
      tabs.openTab = vi.fn()
      await wrapper.find("button").trigger("click")
      expect(tabs.openTab).toHaveBeenCalledWith({
        kind: "symbiont",
        id: "symbiont:s1",
        name: "claude",
      })
      wrapper.unmount()
    },
  )

  it("says that there is something new rather than that it waits", async () => {
    const wrapper = await rows([one({ unread: 2 })])
    expect(wrapper.text()).toContain("2 new")
    wrapper.unmount()
  })

  it("stays empty on a server without them, and keeps the rows through a failed request", async () => {
    const wrapper = await rows([one()])
    symbiontsAPI.list.mockRejectedValue({ response: { status: 502 } })
    await useSymbiontsStore().load()
    await flushPromises()
    expect(wrapper.findAll("button")).toHaveLength(1)
    symbiontsAPI.list.mockRejectedValue({ response: { status: 409 } })
    await useSymbiontsStore().load()
    await flushPromises()
    expect(wrapper.findAll("button")).toHaveLength(0)
    wrapper.unmount()
  })
})
