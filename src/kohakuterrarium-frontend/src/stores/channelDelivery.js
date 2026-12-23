/** Tells the user which other machines a channel message did not reach. */

import { useLocaleStore } from "@/stores/locale"
import { useNotificationsStore } from "@/stores/notifications"
import { translate } from "@/utils/i18n"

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
