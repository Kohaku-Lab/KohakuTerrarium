/** What this user has seen of the short lessons, and what they wanted first of KT. */

import { reactive } from "vue"

import api from "@/platform/api/api"
import { accountKey } from "@/platform/hosts/accountKey"

/** `isNew`: lessons may open by themselves. `way`: `creature` or `gem`, empty while not chosen. */
export const kept = reactive({ of: "", isNew: false, way: "", seen: [], loaded: false })

let asking = null

/** Ask the server what this user has seen; once for every account. */
export function loadKept() {
  const of = accountKey("lessons")
  if (kept.of === of) return asking || Promise.resolve()
  Object.assign(kept, { of, isNew: false, way: "", seen: [], loaded: false })
  const mine = api
    .get("/lessons")
    .then(({ data }) => {
      if (kept.of === of) Object.assign(kept, { isNew: data.new, way: data.way, seen: data.seen })
    })
    // Without an answer nothing opens by itself.
    .catch(() => {})
    .finally(() => {
      if (kept.of === of) kept.loaded = true
      if (asking === mine) asking = null
    })
  return (asking = mine)
}

/** Remember what the user wants first; empty asks again. */
export async function chooseWay(way) {
  await api.post("/lessons/way", { way })
  kept.way = way
}
