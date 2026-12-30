/** Why a server is no machine yet, in the words of the page. */

import { signsShown } from "@/design/format/signs"
import { refusalText } from "@/features/worksAt/reasons"

/** Whether a reason is of this kind, and none that a place to work at has too. */
export const isOwn = (reason) => reason?.of === "machine"

/** The sentence for a reason of {@link isOwn}. */
export function sentenceOf(reason, t) {
  const facts = Object.fromEntries(
    Object.entries(reason).map(([name, value]) => [name, signsShown(String(value ?? ""))]),
  )
  return t(`bySsh.why.${reason.code}`, facts)
}

/** The reason in a refused request. */
export function refusedText(error, t) {
  const told = error?.response?.data?.detail
  return isOwn(told) ? sentenceOf(told, t) : refusalText(error, t)
}
