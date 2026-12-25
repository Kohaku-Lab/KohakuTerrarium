/** Where the session of a `historyRow` stands, in words of `t`; the server names what else has it open. */

import { awayOn } from "@/features/history/list/historyRows"
import { inPageLanguage } from "@/platform/api/said"

export function statusText(row, t) {
  if (row.status === "elsewhere") return inPageLanguage(row.openIn, "text")
  const machine = row.status === "away" ? awayOn(row) : ""
  if (machine) return t("lab.history.status.awayOn", { machine })
  return t(`lab.history.status.${row.status}`)
}
