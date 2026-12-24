/** Delete something at once in the eyes of the user, with a few seconds to take that back. */

import { useNotificationsStore } from "@/features/attention/store/notifications"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"

export const UNDO_MS = 6000

// The notices that still offer Undo, each as what ends it, and the requests on their way.
const offered = new Set()
const running = new Set()

/**
 * Say `title` and `body` with an Undo button. `remove` deletes `name` once the notice is
 * gone; `back` shows it again when the user takes that back, before `onUndo`, or when
 * `remove` fails. The caller hides it before. A page that closes carries it out too, so
 * `remove` starts its requests at once and with `OUTLIVES_PAGE`.
 */
export function deleteWithUndo({ name, title, body = "", remove, back, onUndo = () => {} }) {
  const notifications = useNotificationsStore()
  const { t } = useI18n()
  let decided = false

  function decide() {
    if (decided) return false
    offered.delete(end)
    return (decided = true)
  }

  function undo() {
    if (!decide()) return
    back()
    onUndo()
  }

  async function carryOut() {
    try {
      await remove()
    } catch (err) {
      back()
      notifications.push({ level: "error", title: name, body: apiErrorDetail(err) })
    }
  }

  const id = notifications.push({
    level: "ok",
    title,
    body,
    actions: [{ label: t("toast.undo"), run: undo }],
    timeoutMs: UNDO_MS,
    onClose() {
      if (!decide()) return
      const task = carryOut().finally(() => running.delete(task))
      running.add(task)
    },
  })
  const end = () => notifications.dismiss(id)
  offered.add(end)
}

/** Carry out every deletion that could still be taken back; resolves when all are done. */
export async function settleDeletions() {
  for (const end of [...offered]) end()
  await Promise.all(running)
}

window.addEventListener("pagehide", settleDeletions)
