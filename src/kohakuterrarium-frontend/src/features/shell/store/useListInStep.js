import { watch } from "vue"

import { useSessionDeleteStore } from "@/features/shell/store/sessionDelete"
import { useSessionRenameStore } from "@/features/shell/store/sessionRename"

/**
 * Keep a list's own copy of saved sessions in step with what this window does to them:
 * a new name shows at once, and deleted sessions leave, then `onDeleted` hears how many it had.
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
      const left = sessions.value.filter((one) => !gone.names.includes(one.name))
      const held = sessions.value.length - left.length
      sessions.value = left
      onDeleted(held)
    },
  )
}
