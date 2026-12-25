import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it } from "vitest"

import WakingForm from "./WakingForm.vue"

beforeEach(() => setActivePinia(createPinia()))

function formOf(trigger) {
  const wrapper = mount(WakingForm, {
    props: {
      triggers: [{ type: "schedule", prompt: "Look.", ...trigger }],
      onUpdate: (triggers) => wrapper.setProps({ triggers }),
    },
  })
  const at = (name) => wrapper.find(`[data-test=${name}]`)
  return {
    at,
    day: (name) => at(`raise-day-${name}`).trigger("click"),
    choose: (value) => at("raise-schedule-days").find("select").setValue(value),
    now: () => wrapper.props("triggers")[0],
  }
}

it("picks the days of a schedule, and leaves its time and its prompt", async () => {
  const form = formOf({ options: { daily_at: "09:00" } })
  expect(form.at("raise-day-mon").exists()).toBe(false)
  await form.choose("month")
  await form.day("last")
  await form.day("5")
  await form.day("1")
  expect(form.now()).toEqual({
    type: "schedule",
    prompt: "Look.",
    options: { daily_at: "09:00", days: [5, "last"] },
  })
  await form.choose("week")
  // The only day that is left cannot be taken away.
  await form.day("mon")
  expect(form.now().options.days).toEqual(["mon"])
  await form.choose("")
  expect(form.now().options).toEqual({ daily_at: "09:00" })
})

it("shows both kinds of days where a config names both, and keeps those that fit", async () => {
  const form = formOf({ hourly_at: 0, days: ["fri", 31] })
  expect(form.at("raise-day-fri").attributes("aria-pressed")).toBe("true")
  expect(form.at("raise-day-last").attributes("aria-pressed")).toBe("true")
  await form.choose("month")
  expect(form.now()).toMatchObject({ hourly_at: 0, options: { days: ["last"] } })
  expect(form.now().days).toBeUndefined()
})
