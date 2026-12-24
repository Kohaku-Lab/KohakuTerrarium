import { watch } from "vue"

import { useSessionDeleteStore } from "@/features/shell/store/sessionDelete"
import { useSessionRenameStore } from "@/features/shell/store/sessionRename"

/**
 * Keep a list's own copy of saved sessions in step with what this window does to them:
 * a new name shows at once, and a deleted session leaves, then `onDeleted` runs.
 */
export function useListInStep(sessions, onDeleted) {
  const renames = useSessionRenameStore()
  const deletes = useSessionDeleteStore()
  watch(
    () => renames.completed,
    (done) => {
      if (!done) return
      const { name, title } = done
      sessions.value = sessions.value.map((one) => (one.name === name ? { ...one, title } : one))
    },
  )
  watch(
    () => deletes.completed,
    (gone) => {
      if (!gone) return
      const left = sessions.value.filter((one) => one.name !== gone.name)
      const held = left.length < sessions.value.length
      sessions.value = left
      onDeleted(held)
    },
  )
}
