import { computed, watch } from "vue"

import { useSessionRenameStore } from "@/features/shell/store/sessionRename"

export const SAVED_SESSION_TITLE = Symbol("savedSessionTitle")

export function useSavedSessionTitle(name, source, applyRename) {
  const renames = useSessionRenameStore()
  watch(
    () => renames.completed,
    (result) => {
      if (result?.name === name()) applyRename(result.title)
    },
  )
  return computed(() => source() || name())
}
