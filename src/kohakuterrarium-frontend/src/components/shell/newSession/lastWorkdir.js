/**
 * The working directory of the last session started from the New session
 * dialog, kept per backend host, user and machine.
 */

import { useAuthStore } from "@/stores/auth"
import { useHostsStore } from "@/stores/hosts"
import { getHybridPrefSync, setHybridPref } from "@/utils/uiPrefs"

function prefKey(what) {
  const hosts = useHostsStore()
  const user = hosts.activeHostId ? hosts.activeUser : useAuthStore().sameOriginUser
  return `kt.newSession.${what}.${hosts.activeHostId || "_same_origin"}.${user?.id ?? "_anonymous"}`
}

/** What was last chosen for `what`, by machine. */
export function readChoices(what) {
  const saved = getHybridPrefSync(prefKey(what), null, { json: true })
  return saved && typeof saved === "object" && !Array.isArray(saved) ? saved : {}
}

/** Best effort: a full or blocked browser storage leaves the old value. */
export function rememberChoice(what, node, value) {
  try {
    setHybridPref(prefKey(what), { ...readChoices(what), [node]: value }, { json: true })
  } catch {
    /* the next dialog starts with the previous choice or the default */
  }
}

/** The remembered directory on machine `node`, or "" when there is none. */
export function lastWorkdir(node) {
  const path = readChoices("workdir")[node]
  return typeof path === "string" ? path : ""
}

export function rememberWorkdir(node, path) {
  rememberChoice("workdir", node, path)
}
