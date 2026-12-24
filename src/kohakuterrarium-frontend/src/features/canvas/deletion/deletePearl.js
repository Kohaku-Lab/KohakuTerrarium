/** Delete one pearl with every version; the notice about it can take that back. */

import { deleteWithUndo } from "@/features/attention/deleteWithUndo"
import { useNotificationsStore } from "@/features/attention/store/notifications"
import "@/platform/i18n/deletionTexts"

/**
 * `remove` deletes it on the server; it, `back` and `onUndo` are called as `deleteWithUndo`
 * says, and the caller hides the pearl before. `sessions` is how many it is deleted from.
 */
export function deletePearl(t, { title, in_chat: inChat }, { sessions = 1, remove, ...calls }) {
  const name = title || t("pearl.name")
  const about = [
    sessions > 1 && t("pearl.delete.sessions", { n: sessions }),
    inChat && t("pearl.delete.inChat"),
  ]
  deleteWithUndo({
    name,
    title: t("pearl.delete.done", { name }),
    body: about.filter(Boolean).join("\n"),
    ...calls,
    async remove() {
      const done = await remove()
      if (!done?.node_waits) return
      const body = t("sessionDelete.machineWaits", { machine: done.node })
      useNotificationsStore().push({ level: "info", title: name, body })
    },
  })
}
