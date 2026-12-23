import { expect, it } from "vitest"

import { dayName, ruleText, whenNext } from "@/features/gems/model/times"
import { translate } from "@/platform/i18n/i18n"

const t = (key, params) => translate("en", key, params)
const NOW = new Date(2026, 11, 23, 22, 0)
const at = (day, hour, minute = 0) => new Date(2026, 11, day, hour, minute).getTime() / 1000

it("says the clock alone today, with the day on another", () => {
  expect(whenNext(at(23, 23, 5), t, "en", NOW)).toBe("23:05")
  expect(whenNext(at(24, 9), t, "en", NOW)).toBe("tomorrow 9:00")
  expect(whenNext(at(26, 9), t, "en", NOW)).toBe("Saturday 9:00")
})

it("goes by the day, not by 24 hours", () => {
  expect(dayName(at(22, 23, 59), t, "en", NOW)).toBe("yesterday")
  expect(dayName(at(16, 9), t, "en", NOW)).toBe("December 16")
})

it("says the rule of an entry", () => {
  expect(ruleText(null, t, "en", NOW)).toBe("")
  expect(ruleText({ kind: "once", at: at(24, 9) }, t, "en", NOW)).toBe("tomorrow 9:00")
  expect(ruleText({ kind: "weekdays", at: "09:00" }, t, "en", NOW)).toBe("Weekdays 09:00")
  expect(ruleText({ kind: "weekly", day: 0, at: "09:00" }, t, "en", NOW)).toBe("Mondays 09:00")
})
