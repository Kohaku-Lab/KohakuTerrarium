/**
 * The working directory of the last session started from the New session
 * dialog, kept per backend host, user and machine.
 */

import { useAuthStore } from "@/stores/auth"
import { useHostsStore } from "@/stores/hosts"
import { getHybridPrefSync, setHybridPref } from "@/utils/uiPrefs"

function prefKey() {
  const hosts = useHostsStore()
  const user = hosts.activeHostId ? hosts.activeUser : useAuthStore().sameOriginUser
  return `kt.newSession.workdir.${hosts.activeHostId || "_same_origin"}.${user?.id ?? "_anonymous"}`
}

function readAll() {
  const saved = getHybridPrefSync(prefKey(), null, { json: true })
  return saved && typeof saved === "object" && !Array.isArray(saved) ? saved : {}
}

/** The remembered directory on machine `node`, or "" when there is none. */
export function lastWorkdir(node) {
  const path = readAll()[node]
  return typeof path === "string" ? path : ""
}

/** Best effort: a full or blocked browser storage leaves the old value. */
export function rememberWorkdir(node, path) {
  try {
    setHybridPref(prefKey(), { ...readAll(), [node]: path }, { json: true })
  } catch {
    /* the next dialog starts in the previous or default directory */
  }
}
