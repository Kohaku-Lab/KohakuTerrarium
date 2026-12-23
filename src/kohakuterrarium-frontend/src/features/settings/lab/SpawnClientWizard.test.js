import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { useHostsStore } from "@/platform/hosts/hosts"
import { nodesAPI } from "@/platform/api/api"

import SpawnClientWizard from "./SpawnClientWizard.vue"

async function openWizard() {
  const wizard = mount(SpawnClientWizard, {
    global: {
      stubs: {
        "el-dialog": { template: "<div><slot /></div>" },
        "el-input": true,
        "el-button": true,
      },
    },
  })
  await wizard.setProps({ modelValue: true })
  await flushPromises()
  return wizard.text()
}

describe("SpawnClientWizard", () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.restoreAllMocks()
  })

  it("names the laboratory port of the backend in use, not the page's", async () => {
    vi.spyOn(nodesAPI, "labStatus").mockResolvedValue({ lab_bind: "0.0.0.0:9100" })
    vi.spyOn(useHostsStore(), "activeHost", "get").mockReturnValue({ url: "https://kt.example" })
    expect(await openWizard()).toContain("--host ws://kt.example:9100 ")
    expect(await openWizard()).toContain("--at-login on")
  })

  it("still gives an address when the laboratory cannot be asked", async () => {
    vi.spyOn(nodesAPI, "labStatus").mockRejectedValue(new Error("no answer"))
    expect(await openWizard()).toContain(`--host ws://${window.location.hostname}:8100 `)
  })
})
