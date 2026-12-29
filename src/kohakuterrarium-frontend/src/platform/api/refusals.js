/** What a server refuses, or cannot tell the end of, in the words of the page. */

import { withContact } from "@/platform/hosts/contact"
import { useHostsStore } from "@/platform/hosts/hosts"
import { useLocaleStore } from "@/platform/i18n/locale"
import { translate } from "@/platform/i18n/i18n"
import { pageOrigin } from "@/platform/hosts/pageOrigin"
import { readSaid } from "@/platform/api/said"
import { reloadPage } from "@/platform/pageVersion/reloadPage"

const TEXTS = {
  foreign_page: "remote.refused.foreignPage",
  page_not_allowed: "remote.refused.unknownPage",
  auth_required: "remote.refused.loginNeeded",
  admin_required: "remote.refused.adminNeeded",
  app_window_only: "remote.startedAgain",
}

// A request without an answer: the machine is gone, or it is only slow.
const LOST = {
  start_cut_off: "startCutOff",
  add_cut_off: "addCutOff",
  machine_lost: "lost",
  machine_away: "notThere",
}
const SLOW = {
  start_slow: "startSlow",
  add_slow: "addSlow",
  machine_slow: "slow",
  machine_starting: "starting",
}
const UNANSWERED = { ...LOST, ...SLOW }
const OWN = "_host"

/** What a request nobody answered was told: `{title, text}`; null for other errors. */
export function unansweredFrom(error) {
  const data = error?.response?.data
  if (!Object.hasOwn(UNANSWERED, data?.code ?? "")) return null
  const say = (key) =>
    translate(useLocaleStore().locale, `machine.${key}`, { machine: data.machine })
  const lost = data.code in LOST
  if (data.machine !== OWN)
    return { title: say(lost ? "lineBroke" : "silent"), text: say(UNANSWERED[data.code]) }
  const slow = data.code === "machine_starting" ? "own.starting" : "own.slow"
  return {
    title: say(lost ? "own.ended" : "own.silent"),
    text: say(lost ? `own.${LOST[data.code]}` : slow),
  }
}

/** Why a way did not open or was not set up, in the words of the page; "" for other errors. */
export function reasonOf(error) {
  const code = error?.response?.data?.detail?.error
  const key = `remote.reason.${code}`
  const text = code ? translate(useLocaleStore().locale, key, { detail: "" }) : key
  return text === key ? "" : text
}

/** Goes to the pairing page, which the entrance answers a device it no longer knows. */
export const toPairing = { go: () => reloadPage() }

function refusalOf(code) {
  const text = translate(useLocaleStore().locale, TEXTS[code], { page: pageOrigin() })
  return code === "admin_required" ? withContact(text) : text
}

/** Put readable text into such an answer; a device that was removed leaves the page. */
export function readRefusal(error) {
  const data = error?.response?.data
  const code = data?.detail?.error
  if (code === "pairing_required" && !useHostsStore().activeHostId) toPairing.go()
  else if (unansweredFrom(error)) data.detail = unansweredFrom(error).text
  else if (data?.code === "node_stopped")
    data.detail = translate(useLocaleStore().locale, "node.stoppedUntil", { time: data.time })
  else if (data?.code === "session_damaged")
    data.detail = translate(useLocaleStore().locale, `history.damage.${data.damage}`)
  // Another KT that belongs to its own window says that itself.
  else if (code === "app_window_only" && useHostsStore().activeHostId) readSaid(error)
  else if (code in TEXTS) data.detail = refusalOf(code)
  else readSaid(error)
}
