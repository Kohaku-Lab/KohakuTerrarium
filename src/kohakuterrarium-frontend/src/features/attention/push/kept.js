/** Whether this browser gets notifications while KT is closed, by host and account. */

import { accountKey } from "@/platform/hosts/accountKey"

const KEY = "kt.push"

/** `{id, ended, told, given, works, arrives}`: its id at the server, whether ended turns, results of a Gems, copies that somebody gave and turns that go on are told, and whether the last message arrived. Null while it is off. */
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
  if (!kept?.arrives) return false
  // These are shown here too while the page is in front, where nothing is sent.
  if (kind === "told" || kind === "given") return kept[kind] !== false && !document.hasFocus()
  return kind === "waiting-input" || (kind === "completed" && kept.ended)
}
