import { expect, it } from "vitest"

import { deeds } from "@/features/gems/model/diary"
import { whyText } from "@/state/gems/why"
import { translate } from "@/platform/i18n/i18n"

const t = (key, params) => translate("en", key, params)
it("names each session of a wake once, and keeps what it told apart", () => {
  const did = [
    { do: "started", session: "a", title: "Tests" },
    { do: "continued", session: "a" },
    { do: "told", text: "Green", result: "r1" },
    { do: "noted", text: "x" },
  ]
  const { told, sessions, others } = deeds({ did })
  expect(told.map((one) => one.result)).toEqual(["r1"])
  expect(sessions.map((one) => one.title)).toEqual(["Tests"])
  expect(others.map((one) => one.do)).toEqual(["noted"])
})

it("says why it woke, with its own words where there are some", () => {
  expect(whyText({ kind: "chosen", text: "" }, t)).toBe("A time it chose")
  expect(whyText({ kind: "chosen", text: "look at CI" }, t)).toBe("A time it chose: look at CI")
  expect(whyText({ kind: "other", text: "a bell" }, t)).toBe("a bell")
})
