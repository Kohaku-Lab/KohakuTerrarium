/** What a server refuses, or cannot tell the end of, in the words of the page. */

import { useHostsStore } from "@/platform/hosts/hosts"
import { useLocaleStore } from "@/platform/i18n/locale"
import { translate } from "@/platform/i18n/i18n"
import { pageOrigin } from "@/platform/hosts/pageOrigin"
import { reloadPage } from "@/platform/pageVersion/reloadPage"

const TEXTS = {
  foreign_page: "remote.refused.foreignPage",
  page_not_allowed: "remote.refused.unknownPage",
}

const CUT_OFF = { start_cut_off: "machine.startCutOff", add_cut_off: "machine.addCutOff" }

/** The machine whose line broke before it said whether it started something; "" for other errors. */
export function cutOffFrom(error) {
  const data = error?.response?.data
  return data?.code in CUT_OFF ? data.machine : ""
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

/** Put readable text into such an answer; a device that was removed leaves the page. */
export function readRefusal(error) {
  const data = error?.response?.data
  const code = data?.detail?.error
  if (code === "pairing_required" && !useHostsStore().activeHostId) toPairing.go()
  else if (cutOffFrom(error))
    data.detail = translate(useLocaleStore().locale, CUT_OFF[data.code], { machine: data.machine })
  else if (code in TEXTS)
    data.detail = translate(useLocaleStore().locale, TEXTS[code], { page: pageOrigin() })
}
