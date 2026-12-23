/** What a server refuses because of where the page comes from, in the words of the page. */

import { useHostsStore } from "@/platform/hosts/hosts"
import { useLocaleStore } from "@/platform/i18n/locale"
import { translate } from "@/platform/i18n/i18n"
import { pageOrigin } from "@/platform/hosts/pageOrigin"
import { reloadPage } from "@/platform/pageVersion/reloadPage"

const TEXTS = {
  foreign_page: "remote.refused.foreignPage",
  page_not_allowed: "remote.refused.unknownPage",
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

/** Put readable text into a refusal of the entrance; a device that was removed leaves the page. */
export function readRefusal(error) {
  const data = error?.response?.data
  const code = data?.detail?.error
  if (code === "pairing_required" && !useHostsStore().activeHostId) toPairing.go()
  else if (code in TEXTS)
    data.detail = translate(useLocaleStore().locale, TEXTS[code], { page: pageOrigin() })
}
