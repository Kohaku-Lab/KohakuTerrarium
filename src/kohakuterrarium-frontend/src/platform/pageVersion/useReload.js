import { ref } from "vue"

import { reloadAnyway, unsavedKinds } from "@/platform/pageVersion/unsavedWork"
import { useSharedT } from "@/platform/i18n/sharedT"

/**
 * Reloading the page on request: at once when nothing is lost, otherwise after
 * a second press. `losing` names what is lost while that question is open. `leave` is
 * another way to load it than the browser's.
 */
export function useReload(leave) {
  const t = useSharedT()
  const losing = ref("")

  function reload() {
    const kinds = losing.value ? [] : unsavedKinds()
    if (!kinds.length) return reloadAnyway(leave)
    losing.value = kinds.map((kind) => t(`update.unsaved.${kind}`)).join(", ")
  }

  return { losing, reload, stay: () => (losing.value = "") }
}
