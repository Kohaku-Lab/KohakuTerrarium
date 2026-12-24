/** Delete the record of a Symbiont, with a few seconds to take that back. */

import { deleteWithUndo } from "@/features/attention/deleteWithUndo"
import { symbiontsAPI } from "@/features/symbionts/api"
import { useSymbiontsStore } from "@/features/symbionts/store/symbionts"
import { useI18n } from "@/platform/i18n/i18n"

export function useForget() {
  const store = useSymbiontsStore()
  const { t } = useI18n()

  const show = (id) => (store.forgotten = store.forgotten.filter((one) => one !== id))

  /** Hide it at once and delete it when the notice goes; `onUndo` runs if the user takes it back. */
  return function forget({ id, name }, onUndo = () => {}) {
    if (store.forgotten.includes(id)) return
    store.forgotten = [...store.forgotten, id]
    deleteWithUndo({
      name,
      title: t("symbionts.forgotten", { name }),
      remove: () => symbiontsAPI.forget(id),
      back: () => show(id),
      onUndo,
    })
  }
}
