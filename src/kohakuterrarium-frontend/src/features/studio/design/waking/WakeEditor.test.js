import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it } from "vitest"

import WakeEditor from "./WakeEditor.vue"

beforeEach(() => setActivePinia(createPinia()))

function editorOf(trigger) {
  const wrapper = mount(WakeEditor, {
    props: {
      trigger: { type: "schedule", prompt: "Look.", ...trigger },
      onUpdate: (next) => wrapper.setProps({ trigger: next }),
    },
  })
  const at = (name) => wrapper.find(`[data-test=${name}]`)
  return {
    at,
    day: (name) => at(`raise-day-${name}`).trigger("click"),
    choose: (value) => at("raise-schedule-days").find("select").setValue(value),
    now: () => wrapper.props("trigger"),
  }
}

it("picks the days of a schedule, and leaves its time and its prompt", async () => {
  const editor = editorOf({ options: { daily_at: "09:00" } })
  expect(editor.at("raise-day-mon").exists()).toBe(false)
  await editor.choose("month")
  await editor.day("last")
  await editor.day("5")
  await editor.day("1")
  expect(editor.now()).toEqual({
    type: "schedule",
    prompt: "Look.",
    options: { daily_at: "09:00", days: [5, "last"] },
  })
  await editor.choose("week")
  // The only day that is left cannot be taken away.
  await editor.day("mon")
  expect(editor.now().options.days).toEqual(["mon"])
  await editor.choose("")
  expect(editor.now().options).toEqual({ daily_at: "09:00" })
})

it("shows both kinds of days where a config names both, and keeps those that fit", async () => {
  const editor = editorOf({ hourly_at: 0, days: ["fri", 31] })
  expect(editor.at("raise-day-fri").attributes("aria-pressed")).toBe("true")
  expect(editor.at("raise-day-last").attributes("aria-pressed")).toBe("true")
  await editor.choose("month")
  expect(editor.now()).toMatchObject({ hourly_at: 0, options: { days: ["last"] } })
  expect(editor.now().days).toBeUndefined()
})

it("makes a time into something that happens on the phone, and back", async () => {
  const editor = editorOf({ options: { daily_at: "09:00", days: ["mon"] } })
  const kind = (value) => editor.at("raise-schedule-kind").find("select").setValue(value)
  await kind("tag")
  await editor.at("raise-tag").setValue("desk")
  await editor.at("raise-happening-hours").find("select").setValue("some")
  await editor.at("raise-happening-until").setValue("06:00")
  expect(editor.now()).toEqual({
    type: "happening",
    prompt: "Look.",
    options: { what: "tag", which: "desk", between: ["18:00", "06:00"], days: ["mon"] },
  })
  // The name was that of a tag; the hours fit whatever happens.
  await kind("left")
  await editor.at("raise-tag").setValue("home")
  expect(editor.now().options).toMatchObject({ what: "left", which: "home" })
  await kind("charging")
  expect(editor.now().options).toEqual({
    what: "charging",
    between: ["18:00", "06:00"],
    days: ["mon"],
  })
  await kind("hourly_at")
  expect(editor.now()).toEqual({
    type: "schedule",
    prompt: "Look.",
    options: { hourly_at: 0, days: ["mon"] },
  })
})
