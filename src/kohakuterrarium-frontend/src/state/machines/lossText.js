import { listText } from "@/platform/i18n/listText"

const MOST = 4

/** What a restart of the creatures ends, rows of `/node/losses`, as one phrase; "" for nothing. */
export function lossText(t, losses, locale) {
  const each = (losses || []).map(({ kind, creature, name }) =>
    t(`node.loss.${kind}`, { creature, name }),
  )
  const told = [...new Set(each)]
  const more = told.length - MOST
  if (more > 1) told.splice(MOST, told.length, t("node.loss.more", { n: more }))
  return told.length ? listText(told, locale) : ""
}
