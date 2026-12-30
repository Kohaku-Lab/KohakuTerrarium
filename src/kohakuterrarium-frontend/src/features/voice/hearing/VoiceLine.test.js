/** What the line over a message box offers when a recording was not written down. */

import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { computed, ref } from "vue"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

import VoiceLine from "@/features/voice/hearing/VoiceLine.vue"

let wrapper
beforeEach(() => setActivePinia(createPinia()))
afterEach(() => {
  wrapper?.unmount()
  wrapper = null
})

function voiceOf({ source, blocked = false, options = [] }) {
  const state = ref("failed")
  const problem = ref({ code: "client_failed", detail: "boom", minutes: 0, kept: true })
  return {
    state,
    problem,
    bound: ref(null),
    seconds: ref(0),
    levels: ref([]),
    done: ref(null),
    hasRecording: computed(() => state.value === "failed" && problem.value?.kept === true),
    retrySource: computed(() => source),
    retryBlocked: computed(() => blocked),
    retryOptions: computed(() => options),
    retry: vi.fn(),
    retryWith: vi.fn(),
    dismiss: vi.fn(),
    cancel: vi.fn(),
    stop: vi.fn(),
    undo: vi.fn(),
  }
}

it("shows where a failed recording will be tried again and offers another model once", async () => {
  const ear = { kind: "client", selector: "ext:qa/ear", label: "Ear" }
  const server = { kind: "server" }
  const voice = voiceOf({ source: ear, options: [{ kind: "server", source: server }] })
  wrapper = mount(VoiceLine, { props: { voice } })
  expect(wrapper.get("[data-test=voice-retry-to]").text()).toContain("Ear")
  await wrapper.get("[data-test=voice-retry]").trigger("click")
  expect(voice.retry).toHaveBeenCalledOnce()
  await wrapper.get("[data-test=voice-retry-kt]").trigger("click")
  expect(voice.retryWith).toHaveBeenCalledWith(server)
})

it("shows the two destinations of a recording that crosses the browser choice", async () => {
  const ear = { kind: "client", selector: "ext:qa/ear", label: "Ear" }
  const server = { kind: "server" }
  const voice = voiceOf({
    source: server,
    blocked: true,
    options: [
      { kind: "server", source: server },
      { kind: "client", source: ear, label: "Ear" },
    ],
  })
  voice.problem.value = { code: "model_changed", detail: "Ear", minutes: 0, kept: true }
  wrapper = mount(VoiceLine, { props: { voice } })
  expect(wrapper.find("[data-test=voice-retry]").exists()).toBe(false)
  expect(wrapper.find("[data-test=voice-choose]").exists()).toBe(false)
  expect(wrapper.find("[data-test=voice-retry-to]").exists()).toBe(false)
  expect(wrapper.find("[data-test=voice-dismiss]").exists()).toBe(true)
  await wrapper.get("[data-test=voice-retry-kt]").trigger("click")
  expect(voice.retryWith).toHaveBeenCalledWith(server)
  await wrapper.get("[data-test=voice-retry-client]").trigger("click")
  expect(voice.retryWith).toHaveBeenCalledWith(ear)
})
