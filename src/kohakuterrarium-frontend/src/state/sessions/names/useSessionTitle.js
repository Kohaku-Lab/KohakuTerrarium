import { computed } from "vue"

import { useProjectsStore } from "@/state/sessions/projects/projects"
import { sessionLabel } from "@/state/sessions/names/sessionLabels"
import { useSessionNames } from "@/state/sessions/names/useSessionNames"

/**
 * What a session is called: `label` is the name the lists give it, `name` what to show, which
 * is an id only when no list, nor `given` (names the caller knows), has a name.
 */
export function useSessionTitle({ target = () => null, savedName = () => null, given = () => [] }) {
  const projects = useProjectsStore()
  const names = useSessionNames()
  const away = computed(() => names.awayRow(target()))
  const row = computed(() => names.rowOf(target(), savedName()))
  const saved = computed(() => row.value?.saved_name || savedName())
  const label = computed(() => sessionLabel(row.value) || away.value?.config_name || "")
  const shown = computed(
    () =>
      names.nameOf(target(), { savedName: savedName(), given: given() }) ||
      target() ||
      savedName() ||
      "",
  )
  const canRename = computed(() => Boolean(saved.value))
  /** The Gem or outside agent that lives in it. */
  const keptBy = computed(() => row.value?.kept_by || null)
  async function rename(text) {
    if (!saved.value || !(await projects.renameSession(saved.value, text))) return false
  }
  return { label, name: shown, keptBy, canRename, rename }
}
