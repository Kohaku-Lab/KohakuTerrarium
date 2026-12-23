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
        "el-input": {
          props: ["modelValue"],
          template: `<input :value="modelValue" @input="$emit('update:modelValue', $event.target.value)" />`,
        },
        "el-button": true,
        "el-checkbox": {
          props: ["modelValue"],
          template: `<button @click="$emit('update:modelValue', !modelValue)" />`,
        },
      },
    },
  })
  await wizard.setProps({ modelValue: true })
  await flushPromises()
  return wizard
}

describe("SpawnClientWizard", () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.restoreAllMocks()
  })

  it("names the laboratory port of the backend in use, not the page's", async () => {
    vi.spyOn(nodesAPI, "labStatus").mockResolvedValue({ lab_bind: "0.0.0.0:9100" })
    vi.spyOn(useHostsStore(), "activeHost", "get").mockReturnValue({ url: "https://kt.example" })
    expect((await openWizard()).text()).toContain("--host ws://kt.example:9100 ")
  })

  it("still gives an address when the laboratory cannot be asked", async () => {
    vi.spyOn(nodesAPI, "labStatus").mockRejectedValue(new Error("no answer"))
    expect((await openWizard()).text()).toContain(`--host ws://${window.location.hostname}:8100 `)
  })

  it("gives the command that also starts it at login once that is chosen", async () => {
    vi.spyOn(nodesAPI, "labStatus").mockResolvedValue({ lab_bind: "0.0.0.0:9100" })
    vi.spyOn(useHostsStore(), "activeHost", "get").mockReturnValue({ url: "https://kt.example" })
    const wizard = await openWizard()
    expect(wizard.text()).toContain("kt client --host ")
    await wizard.find("[data-test='wizard-at-login']").trigger("click")
    expect(wizard.text()).toContain(
      "kt service install --client --name worker-1 --host-url ws://kt.example:9100 --host-token <paste-token-here>",
    )
    expect(wizard.text()).not.toContain("kt client --host ")
  })

  it("says of the address in the field whether the connection is encrypted", async () => {
    vi.spyOn(nodesAPI, "labStatus").mockResolvedValue({ lab_bind: "0.0.0.0:9100" })
    vi.spyOn(useHostsStore(), "activeHost", "get").mockReturnValue({ url: "https://kt.example" })
    const wizard = await openWizard()
    expect(wizard.text()).toContain("This connection is not encrypted")
    await wizard.find("input").setValue("wss://kt.example/lab")
    expect(wizard.text()).toContain("This connection is encrypted")
    expect(wizard.text()).not.toContain("not encrypted")
    await wizard.find("input").setValue("ws://127.0.0.1:9100")
    expect(wizard.text()).not.toContain("encrypted")
  })
})
