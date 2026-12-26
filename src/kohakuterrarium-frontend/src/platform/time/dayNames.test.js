import { beforeAll, expect, it } from "vitest"

import { translate } from "@/platform/i18n/i18n"
import { daysText, readDays } from "@/platform/time/dayNames"
import { loadLocale } from "@/platform/i18n/locales"

beforeAll(() => loadLocale("zh-TW"))

const t = (key, params) => translate("en", key, params)

it.each([
  [["thu", "Monday", "mon"], ["mon", "thu"], "Every Monday and Thursday"],
  ["mon,tue,wed,thu,fri", ["mon", "tue", "wed", "thu", "fri"], "Every Monday to Friday"],
  ["mon,wed,thu,fri", ["mon", "wed", "thu", "fri"], "Every Monday and Wednesday to Friday"],
  ["5, 31", [5, "last"], "Every month on day 5 and the last day"],
  [20, [20], "Every month on day 20"],
  [["last", "sun"], ["sun", "last"], "Every Sunday · Every month on the last day"],
  [["funday", 0, 32, null], [], ""],
  [undefined, [], ""],
])("reads and tells the days %o", (written, days, words) => {
  expect(readDays(written)).toEqual(days)
  expect(daysText(written, t, "en")).toBe(words)
})

it("tells the days in Chinese without gaps between the words", () => {
  const chinese = (key, params) => translate("zh-TW", key, params)
  expect(daysText(["mon", "thu"], chinese, "zh-TW")).toBe("每星期一和星期四")
  expect(daysText("mon,tue,wed,thu,fri", chinese, "zh-TW")).toBe("每星期一到星期五")
})
