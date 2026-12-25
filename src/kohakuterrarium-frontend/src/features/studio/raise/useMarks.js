/** Which creatures of the open folder wait for the user or are at work, looked up while somebody shows it. */

import { onBeforeUnmount, onMounted, ref, watch } from "vue"

import { raiseAPI } from "@/features/studio/store/api"
import { useStudioWorkspaceStore } from "@/features/studio/store/workspace"
import { createVisibilityInterval } from "@/platform/time/useVisibilityInterval"

const LOOK_MS = 3000

const marks = ref({})
let shown = 0

async function look() {
  try {
    marks.value = useStudioWorkspaceStore().isOpen ? await raiseAPI.marks() : {}
  } catch {
    // The server is away.
    marks.value = {}
  }
}

const looking = createVisibilityInterval(look, LOOK_MS, { immediate: true })

/** `{ [folder of the creature]: "asks" | "busy" }` */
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
