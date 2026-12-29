/** What an entry of the diary says, in the words and parts the page shows. */

import { clockTime } from "@/platform/time/clockTime"

/** One line for wakes that found nothing: how often, and within one day from when to when. */
export function quietText({ quiet, days }, t) {
  if (quiet.length === 1) return t("gems.diary.quiet")
  const text = t("gems.diary.quietMany", { n: quiet.length })
  if (days) return text
  const [from, to] = [quiet.at(-1), quiet[0]].map((one) => clockTime(one.started))
  return from === to ? `${to} ${text}` : t("gems.diary.within", { from, to, text })
}

/** What a wake told the user, what it asked them, its sessions, the settings it changed, and everything else it did. */
export function deeds(entry) {
  const did = entry.did || []
  const sessions = new Map()
  for (const one of did) {
    if (!["started", "continued"].includes(one.do)) continue
    if (!sessions.has(one.session)) sessions.set(one.session, one)
  }
  return {
    told: did.filter((one) => one.do === "told"),
    asked: did.filter((one) => one.do === "asked"),
    sessions: [...sessions.values()],
    set: did.filter((one) => one.do === "set"),
    others: did.filter((one) => !["told", "asked", "started", "continued", "set"].includes(one.do)),
  }
}

/** The last part of a path. */
export const nameOf = (path) => path.split(/[\\/]/).filter(Boolean).at(-1) || path
