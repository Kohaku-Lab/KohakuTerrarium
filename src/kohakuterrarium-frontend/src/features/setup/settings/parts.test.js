/** What the first setup asks, on the pages of the settings it belongs to. */

import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

import { ownerView } from "@/features/setup/testing"

const server = vi.hoisted(() => ({ chosen: "ask", refuses: false }))
vi.mock("@/state/setup/setupApi", () => ({
  setupAPI: {
    view: async () => server.view(),
    approvals: async (chosen) => {
      if (server.refuses) throw new Error("read only")
      server.chosen = chosen
    },
  },
}))
vi.mock("@/features/setup/sessions", () => ({ errorOf: (error) => error.message }))

import ApprovalsGroup from "@/features/settings/behaviour/ApprovalsGroup.vue"
import { setup } from "@/state/setup/state"

const ElSwitch = {
  props: ["modelValue"],
  emits: ["change"],
  template: "<button @click=\"$emit('change', !modelValue)\">{{ modelValue }}</button>",
}
const at = (part, name) => part.find(`[data-test="${name}"]`)
async function open(part) {
  const shown = mount(part, { global: { stubs: { ElSwitch } } })
  await flushPromises()
  return shown
}
async function press(part, name) {
  await at(part, name).trigger("click")
  await flushPromises()
}

beforeEach(() => {
  setActivePinia(createPinia())
  Object.assign(setup, { view: null, failed: false })
  Object.assign(server, {
    chosen: "ask",
    refuses: false,
    view() {
      const view = ownerView({ connected: true, model: "m/x" })
      return { ...view, approvals: { ...view.approvals, chosen: this.chosen } }
    },
  })
})

it("switches the questions off for everything at once, and on again", async () => {
  const part = await open(ApprovalsGroup)
  await press(part, "setup-asks")
  expect([server.chosen, at(part, "setup-asks").text()]).toEqual(["free", "false"])
  await press(part, "setup-asks")
  expect([server.chosen, at(part, "setup-asks").text()]).toEqual(["ask", "true"])
  server.refuses = true
  await press(part, "setup-asks")
  expect(at(part, "setup-asks").text()).toBe("true")
  expect(part.text()).toContain("read only")
})
