/** One generation of a creature in a line: when it was made, and what was asked for. */

import { clockTime } from "@/platform/time/clockTime"
import { CLOCK, dateText } from "@/platform/time/dateText"

function whenMade(at, now) {
  const date = new Date(at)
  if (date.toDateString() === now.toDateString()) return clockTime(date / 1000)
  return dateText(date, { month: "numeric", day: "numeric", ...CLOCK })
}

/** `one` is a row of `raiseAPI.generations`: when it was made, and why, each in words. */
export function generationParts(one, t, now = new Date()) {
  // What Studio wrote around the first wish is not what the user said.
  const why = one.why
    .trim()
    .replace(t("raise.wish", { wish: "" }).trim(), "")
    .trim()
  const said = why && one.by === "back" ? t("raise.compare.back", { why }) : why
  return { when: whenMade(one.at, now), why: said || t("raise.compare.hand") }
}

/** The same in one line; `one` may be the `generation` of a session in the list too. */
export function generationText(one, t, now = new Date()) {
  const { when, why } = generationParts(one, t, now)
  return [one.now ? t("raise.compare.now") : when, why].join(" · ")
}
