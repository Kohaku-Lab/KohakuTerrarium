/** What the entrance for paired devices refuses, in the words of the page. */

import { useHostsStore } from "@/stores/hosts"
import { useLocaleStore } from "@/stores/locale"
import { translate } from "@/utils/i18n"

const TEXTS = {
  only_at_computer: "remote.refused.onlyAtComputer",
  foreign_page: "remote.refused.foreignPage",
}

/** Goes to the pairing page, which the entrance answers a device it no longer knows. */
export const toPairing = { go: () => window.location.reload() }

/** Put readable text into a refusal of the entrance; a device that was removed leaves the page. */
export function readRefusal(error) {
  const data = error?.response?.data
  const code = data?.detail?.error
  if (code === "pairing_required" && !useHostsStore().activeHostId) toPairing.go()
  else if (code in TEXTS) data.detail = translate(useLocaleStore().locale, TEXTS[code])
}
