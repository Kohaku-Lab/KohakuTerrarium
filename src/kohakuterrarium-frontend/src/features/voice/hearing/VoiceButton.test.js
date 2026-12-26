import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { computed, ref } from "vue"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import VoiceButton from "@/features/voice/hearing/VoiceButton.vue"

/** Something to speak into: `state` is `idle` or `recording`. */
function box() {
  const state = ref("idle")
  const start = () => (state.value = "recording")
  const stop = () => (state.value = "idle")
  const busy = computed(() => state.value !== "idle")
  return { state, busy, start, stop, cancel: stop, toggle: () => (busy.value ? stop() : start()) }
}

/** An event that happened at `ms`, whenever the page comes to hear of it. */
function at(ms, event) {
  Object.defineProperty(event, "timeStamp", { value: ms })
  return event
}

describe("the microphone button", () => {
  let voice, button, wrapper
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"] })
    setActivePinia(createPinia())
    voice = box()
    wrapper = mount(VoiceButton, { props: { voice } })
    button = wrapper.element
  })
  afterEach(() => {
    wrapper.unmount()
    vi.useRealTimers()
  })

  /** The page is busy with something else before it hears of the next. */
  const busy = () => vi.setSystemTime(Date.now() + 500)

  it.each([
    ["a press goes on, also on a page that hears late of its end", 80, "recording"],
    ["letting go of a held one ends it", 900, "idle"],
  ])("%s", (_name, held, state) => {
    button.dispatchEvent(at(1000, new MouseEvent("pointerdown", { bubbles: true })))
    busy()
    button.dispatchEvent(at(1000 + held, new MouseEvent("pointerup", { bubbles: true })))
    button.dispatchEvent(at(1000 + held, new MouseEvent("click", { bubbles: true })))
    expect(voice.state.value).toBe(state)
  })

  it.each([
    ["the keys do the same", 80, "recording"],
    ["and end it when they were held", 900, "idle"],
  ])("%s", (_name, held, state) => {
    const keys = { code: "Space", ctrlKey: true, shiftKey: true, cancelable: true }
    window.dispatchEvent(at(1000, new KeyboardEvent("keydown", keys)))
    busy()
    window.dispatchEvent(at(1000 + held, new KeyboardEvent("keyup", keys)))
    expect(voice.state.value).toBe(state)
  })
})
