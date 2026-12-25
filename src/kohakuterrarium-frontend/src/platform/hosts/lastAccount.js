/** Which account used each server in this browser last, kept over a reload. */

import { readLocalPref, writeLocalPref } from "@/platform/prefs/uiPrefs"

const keyOf = (hostId) => `kt.account.${hostId || "_same_origin"}`

/** The id of the account that used the server last, or null. */
export function lastAccountOf(hostId) {
  return readLocalPref(keyOf(hostId))
}

export function keepLastAccount(hostId, id) {
  writeLocalPref(keyOf(hostId), id)
}
