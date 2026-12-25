/** Which creatures of the open folder wait for the user or are at work, looked up while somebody shows it. */

import { onBeforeUnmount, onMounted, ref } from "vue"

import { raiseAPI } from "@/features/studio/api/api"
import { createVisibilityInterval } from "@/platform/time/useVisibilityInterval"

const LOOK_MS = 3000

const marks = ref({})
let shown = 0

const looking = createVisibilityInterval(
  async () => {
    try {
      marks.value = await raiseAPI.marks()
    } catch {
      // No folder is open, or the server is away.
      marks.value = {}
    }
  },
  LOOK_MS,
  { immediate: true },
)

/** `{ [folder of the creature]: "asks" | "busy" }` */
export function useMarks() {
  onMounted(() => {
    if (!shown++) looking.start()
  })
  onBeforeUnmount(() => {
    if (!--shown) looking.stop()
  })
  return marks
}
