import { computed } from "vue"

import { useProjectsStore } from "@/state/sessions/projects/projects"
import { useSessionMarksStore } from "@/state/sessions/saved/sessionMarks"

/** The user's marks of sessions as the rail lists by them; its switch for hidden projects shows hidden sessions too. */
export function useShownMarks() {
  const marks = useSessionMarksStore()
  const projects = useProjectsStore()
  return computed(() => ({
    isPinned: marks.isPinned,
    isHidden: marks.isHidden,
    showHidden: projects.includeHidden,
  }))
}
