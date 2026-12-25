/** Whether this browser gets notifications while KT is closed, by host and account. */

import { inSight } from "@/platform/device/pageInSight"
import { accountKey } from "@/platform/hosts/accountKey"

const KEY = "kt.push"

/** `{id, ended, told, works}`: its id at the server, whether ended turns and results of a Gems are told, and whether the last message arrived. Null while it is off. */
export function keptPush() {
  try {
    const kept = JSON.parse(localStorage.getItem(accountKey(KEY)))
    return kept?.id ? kept : null
  } catch {
    return null
  }
}

export function keepPush(kept) {
  try {
    if (kept) localStorage.setItem(accountKey(KEY), JSON.stringify(kept))
    else localStorage.removeItem(accountKey(KEY))
  } catch {
    // Without storage it is on until the page is closed.
  }
}

/** Whether the server tells this browser of an event of `kind`, so that the page need not. */
export function pushTells(kind) {
  const kept = keptPush()
  if (!kept?.works) return false
  // What a Gems tells is shown here too while the page is in front, where nothing is sent.
  if (kind === "told") return kept.told !== false && !inSight.value
  return kind === "waiting-input" || (kind === "completed" && kept.ended)
}
