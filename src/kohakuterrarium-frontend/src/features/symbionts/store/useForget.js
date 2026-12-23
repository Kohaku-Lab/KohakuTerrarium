/** Delete the record of a Symbiont, with a few seconds to take that back. */

import { symbiontsAPI } from "@/features/symbionts/api"
import { useSymbiontsStore } from "@/features/symbionts/store/symbionts"
import { useNotificationsStore } from "@/features/attention/store/notifications"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"

export const UNDO_MS = 6000

export function useForget() {
  const store = useSymbiontsStore()
  const notifications = useNotificationsStore()
  const { t } = useI18n()

  const show = (id) => (store.forgotten = store.forgotten.filter((one) => one !== id))

  /** Hide it at once and delete it when the notice goes; `onUndo` runs if the user takes it back. */
  return function forget({ id, name }, onUndo = () => {}) {
    if (store.forgotten.includes(id)) return
    store.forgotten = [...store.forgotten, id]
    const timer = window.setTimeout(async () => {
      try {
        await symbiontsAPI.forget(id)
      } catch (err) {
        show(id)
        notifications.push({ level: "error", title: name, body: apiErrorDetail(err) })
      }
    }, UNDO_MS)
    const undo = () => {
      window.clearTimeout(timer)
      show(id)
      onUndo()
    }
    notifications.push({
      level: "ok",
      title: t("symbionts.forgotten", { name }),
      actions: [{ label: t("symbionts.undo"), run: undo }],
      timeoutMs: UNDO_MS,
    })
  }
}
