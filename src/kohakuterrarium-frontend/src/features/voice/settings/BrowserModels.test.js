/** A ready KT model must take over from the browser only after a successful selection. */
import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { expect, it, vi } from "vitest"
import { nextTick } from "vue"

import { chooseClient, currentClient } from "../hearing/client"
import VoiceChoices from "./VoiceChoices.vue"

import { browserRecognizers } from "../recognizers"

const auth = vi.hoisted(() => ({ mayChangeHost: true }))
vi.mock("@/platform/hosts/auth", () => ({ useAuthStore: () => auth }))

it("allows a guest to choose on this device without exposing host controls", async () => {
  setActivePinia(createPinia())
  const ear = { selector: "ext:qa/ear", label: "Ear" }
  const previous = browserRecognizers.list
  auth.mayChangeHost = false
  browserRecognizers.list = () => [ear]
  try {
    const all = {
      settings: { value: { model: "house", models: [{ selector: "house", name: "House" }] } },
      busy: { value: false },
      error: { value: "" },
    }
    const wrapper = mount(VoiceChoices, { props: { all } })
    expect(wrapper.find("[data-test=voice-follow]").exists()).toBe(false)
    await wrapper.get('[data-test="voice-browser-ext:qa/ear"]').trigger("click")
    expect(currentClient()).toEqual(ear)
    await wrapper.get("[data-test=voice-browser-server]").trigger("click")
    expect(currentClient()).toBeNull()
    wrapper.unmount()
  } finally {
    browserRecognizers.list = previous
    auth.mayChangeHost = true
  }
})

it.each([true, false])(
  "switches from browser to a ready KT model (accepted: %s)",
  async (accepted) => {
    setActivePinia(createPinia())
    const ear = { selector: "ext:qa/ear", label: "Ear" }
    chooseClient(ear)
    const one = {
      id: "a",
      name: "A",
      status: "ready",
      selector: "this-computer/a",
      languages: [],
      memory: 1,
    }
    const all = {
      settings: {
        value: { model: one.selector, local: [one], models: [], offered: [], providers: [] },
      },
      busy: { value: false },
      error: { value: "" },
      choose: async (selector) => accepted && selector === one.selector,
    }
    const wrapper = mount(VoiceChoices, {
      props: { all },
      global: { stubs: { AddVoiceModel: true } },
    })
    const row = wrapper.get("[data-test=voice-here-a] button[aria-pressed]")
    await row.trigger("click")
    await nextTick()
    expect(currentClient()).toEqual(accepted ? null : ear)
    expect(row.attributes("aria-pressed")).toBe(String(accepted))
  },
)
