/** One generation of a creature in a line: when it was made, and what was asked for. */

import { clockTime } from "@/platform/time/clockTime"
import { CLOCK, dateText } from "@/platform/time/dateText"

function whenMade(at, now) {
  const date = new Date(at)
  if (date.toDateString() === now.toDateString()) return clockTime(date / 1000)
  return dateText(date, { month: "numeric", day: "numeric", ...CLOCK })
}

/** `one` is a row of `raiseAPI.generations`, or the `generation` of a session in the list. */
export function generationText(one, t, now = new Date()) {
  const when = one.now ? t("raise.compare.now") : whenMade(one.at, now)
  // What Studio wrote around the first wish is not what the user said.
  const why = one.why
    .trim()
    .replace(t("raise.wish", { wish: "" }).trim(), "")
    .trim()
  if (!why) return [when, t("raise.compare.hand")].join(" · ")
  return [when, one.by === "back" ? t("raise.compare.back", { why }) : why].join(" · ")
}
