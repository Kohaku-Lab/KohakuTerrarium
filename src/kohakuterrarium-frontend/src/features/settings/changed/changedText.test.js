import { expect, it } from "vitest"

import { changedText, LABELS } from "@/features/settings/changed/changedText"
import { translate } from "@/platform/i18n/i18n"
import { messages } from "@/platform/i18n/locales"

const t = (key, params) => translate("en", key, params)

it("has a text of the page behind every label", () => {
  for (const key of Object.values(LABELS)) expect(messages.en, key).toHaveProperty([key])
})

it("tells a change in the words of the page, and names of things as they are", () => {
  const set = (setting, ...changes) =>
    changedText(
      { setting, text: "raw", changes: changes.map(([name, was, now]) => ({ name, was, now })) },
      t,
    )
  expect(set("logs", ["keep_days", "30", "4"])).toBe("Log files · Delete after days: 30 → 4")
  expect(set("look", ["theme", "system", "dark"], ["language", "en", "zh-TW"])).toBe(
    "Theme: As the system → Dark; Language: English → 繁體中文",
  )
  expect(set("session-summary", ["source", "llm", "off"])).toBe(
    "Session summaries · Written by: The model → off",
  )
  expect(set("computer-places", ["places", "off", "on"], ["network", "off", "on"])).toBe(
    "Where creatures work: off → on; Where creatures work · Internet: off → on",
  )
  expect(set("modules", ["budget", "off", "on"])).toBe("budget: off → on")
  expect(set("packages", ["kt-biome", "not there", "1.2"])).toBe("kt-biome: not installed → 1.2")
  expect(
    set("gems", ["Old Ruby slots", "none", "09:00"], ["Old Ruby rhythm", "day", "patrol"]),
  ).toBe("Old Ruby · Fixed times: not set → 09:00; Old Ruby · Rhythm: A day of its own → Rounds")
  // An entry written before the changes were kept one by one.
  expect(changedText({ setting: "logs", text: "keep_days: 30 → 4" }, t)).toBe("keep_days: 30 → 4")
})
