/** Tells the user which other machines a channel message did not reach. */

import { useLocaleStore } from "@/platform/i18n/locale"
import { useNotificationsStore } from "@/state/attention/notifications"
import { translate } from "@/platform/i18n/i18n"
import { useRoomsStore } from "@/state/rooms/rooms"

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
  // The message itself says so from then on.
  if (sent?.held_for?.length) void useRoomsStore().load()
  show("machine.messageLost", sent?.not_delivered_to)
}
