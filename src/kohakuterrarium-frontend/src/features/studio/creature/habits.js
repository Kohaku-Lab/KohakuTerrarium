/** What the plugins of KT make of a creature, said as its habits. */

import { inARow, standingText } from "@/features/settings/modules/moduleEntries"
import { listText } from "@/platform/i18n/listText"

const firstSentence = (text) =>
  /^.*?(?:[.;](?=\s|$)|[。；])/s
    .exec(text || "")?.[0]
    .replace(/;$/, ".")
    .replace(/；$/, "。") ||
  text ||
  ""

/** When a creature with the gate asks: before every tool, before a change, or before some tools. */
function asking(options, t) {
  const gated = options?.gated_tools || []
  if (gated.length && !gated.includes("*"))
    return t("raise.habit.permgate.named", { names: listText(gated) })
  return t(options?.skip_unchanging ? "raise.habit.permgate.changes" : "raise.habit.permgate")
}

/** What a plugin of the catalog gives a creature, after what it would do here now. */
export function habitNow(plugin, options, t) {
  return inARow([standingText(plugin, t), habitText(plugin, options, t)])
}

/** `plugin` is the row of the catalog; one that is not of KT says its own first sentence. */
export function habitText(plugin, options, t) {
  if (!plugin) return ""
  if (plugin.source !== "builtin") return firstSentence(plugin.description)
  if (plugin.name === "permgate") return asking(options, t)
  const key = `raise.habit.${plugin.name}`
  const said = t(key)
  return said === key ? firstSentence(plugin.description) : said
}
