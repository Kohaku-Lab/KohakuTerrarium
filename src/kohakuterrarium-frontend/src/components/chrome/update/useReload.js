import { ref } from "vue"

import { reloadAnyway, unsavedKinds } from "@/utils/pageVersion/unsavedWork"
import { useI18n } from "@/utils/i18n"

/**
 * Reloading the page on request: at once when nothing is lost, otherwise after
 * a second press. `losing` names what is lost while that question is open.
 */
export function useReload() {
  const { t } = useI18n()
  const losing = ref("")

  function reload() {
    const kinds = losing.value ? [] : unsavedKinds()
    if (!kinds.length) return reloadAnyway()
    losing.value = kinds.map((kind) => t(`update.unsaved.${kind}`)).join(", ")
  }

  return { losing, reload, stay: () => (losing.value = "") }
}
