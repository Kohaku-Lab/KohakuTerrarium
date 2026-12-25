/** One generation of a creature in a line: when it was made, and what was asked for. */

import { whenNext } from "@/features/gems/model/times"
import "@/platform/i18n/gemsTexts"

/** `one` is a row of `raiseAPI.generations`. */
export function generationText(one, t, locale, now = new Date()) {
  const when = one.now
    ? t("raise.compare.now")
    : whenNext(Date.parse(one.at) / 1000, t, locale, now)
  const why = one.why.trim()
  if (!why) return [when, t("raise.compare.hand")].join(" · ")
  return [when, one.by === "back" ? t("raise.compare.back", { why }) : why].join(" · ")
}
