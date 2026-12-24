import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/features/shell/store/runtimeLifecycle", () => ({
  stopRuntime: vi.fn(),
}))

import ConfirmStopDialog from "./ConfirmStopDialog.vue"
import { stopRuntime } from "@/features/shell/store/runtimeLifecycle"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"

beforeEach(() => {
  setActivePinia(createPinia())
})

describe("ConfirmStopDialog", () => {
  it("stops and detaches the selected runtime", async () => {
    const tabs = useTabsStore()
    stopRuntime.mockResolvedValue()
    const detach = vi.spyOn(tabs, "detach").mockResolvedValue()
    const wrapper = mount(ConfirmStopDialog, {
      props: {
        instance: {
          id: "runtime-one",
          config_name: "alice",
          type: "creature",
        },
      },
    })

    await wrapper.findAll("button").at(-1).trigger("click")
    await flushPromises()

    expect(stopRuntime).toHaveBeenCalledWith("runtime-one")
    expect(detach).toHaveBeenCalledWith("runtime-one")
    expect(stopRuntime.mock.invocationCallOrder[0]).toBeLessThan(detach.mock.invocationCallOrder[0])
    expect(wrapper.emitted("stopped")).toHaveLength(1)
  })

  it("says why the session could not be stopped, and stays open", async () => {
    stopRuntime.mockRejectedValue({ response: { data: { detail: "the machine is away" } } })
    const wrapper = mount(ConfirmStopDialog, {
      props: { instance: { id: "one", config_name: "alice", type: "creature" } },
    })
    await wrapper.findAll("button").at(-1).trigger("click")
    await flushPromises()
    expect(document.body.textContent).toContain("the machine is away")
    expect(wrapper.emitted("stopped")).toBeUndefined()
  })
})
