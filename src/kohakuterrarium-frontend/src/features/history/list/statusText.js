/** Where the session of a `historyRow` stands, in words of `t`; the server names what else has it open. */

import { awayOn } from "@/state/sessions/saved/historyRows"
import { inPageLanguage } from "@/platform/api/said"

export function statusText(row, t) {
  if (row.status === "elsewhere") return inPageLanguage(row.openIn, "text")
  if (row.ofPort) return t("lab.history.status.ofPort", { port: row.ofPort })
  const machine = row.status === "away" ? awayOn(row) : ""
  if (machine) return t("lab.history.status.awayOn", { machine })
  return t(`lab.history.status.${row.status}`)
}

/** The same in a whole sentence, "" for one that runs. */
export function statusHint(row, t) {
  if (row.status === "running") return ""
  if (row.ofPort) return t("lab.history.status.ofPortHint", { port: row.ofPort })
  if (row.formerEnds) return t("lab.history.status.formerEndsHint")
  return t(`lab.history.status.${row.status}Hint`)
}
