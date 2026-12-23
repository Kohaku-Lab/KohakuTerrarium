/** Tells the user which other machines a channel message did not reach. */

import { useLocaleStore } from "@/platform/i18n/locale"
import { useNotificationsStore } from "@/features/attention/store/notifications"
import { translate } from "@/platform/i18n/i18n"

/** Show one line per outcome of a sent channel message (the answer of the send route). */
export function noteDelivery(sent) {
  const lang = useLocaleStore().current || "en"
  const show = (key, machines) => {
    if (!machines?.length) return
    useNotificationsStore().push({
      level: "warn",
      title: translate(lang, key, { machines: machines.join(", ") }),
    })
  }
  show("machine.messageWaits", sent?.held_for)
  show("machine.messageLost", sent?.not_delivered_to)
}
