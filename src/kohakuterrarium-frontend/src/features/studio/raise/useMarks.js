/** Which creatures and teams of the open folder wait for the user or are at work, looked up while somebody shows it. */

import { onBeforeUnmount, onMounted, ref, watch } from "vue"

import { raiseAPI } from "@/features/studio/store/api"
import { useStudioWorkspaceStore } from "@/features/studio/store/workspace"
import { createVisibilityInterval } from "@/platform/time/useVisibilityInterval"

const LOOK_MS = 3000

const NONE = { creatures: {}, teams: {} }
const marks = ref(NONE)
let shown = 0

async function look() {
  try {
    if (!useStudioWorkspaceStore().isOpen) return void (marks.value = NONE)
    const [creatures, teams] = await Promise.all([raiseAPI.marks(), raiseAPI.marks("teams")])
    marks.value = { creatures, teams }
  } catch {
    // The server is away.
    marks.value = NONE
  }
}

const looking = createVisibilityInterval(look, LOOK_MS, { immediate: true })

/** `{ creatures: { [folder]: "asks" | "busy" }, teams }` */
export function useMarks() {
  const ws = useStudioWorkspaceStore()
  watch(
    () => ws.root,
    () => void look(),
  )
  onMounted(() => {
    if (!shown++) looking.start()
  })
  onBeforeUnmount(() => {
    if (!--shown) looking.stop()
  })
  return marks
}
