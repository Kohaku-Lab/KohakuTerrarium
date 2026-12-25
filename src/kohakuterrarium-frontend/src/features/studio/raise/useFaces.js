/** The pictures of the creatures of the open folder, looked up again whenever its list was. */

import { ref, watch } from "vue"

import { raiseAPI } from "@/features/studio/store/api"
import { useStudioWorkspaceStore } from "@/features/studio/store/workspace"

const faces = ref({})
let asked = 0

/** `{ [folder]: look }` */
export function useFaces() {
  const ws = useStudioWorkspaceStore()
  watch(
    () => ws.summary,
    async () => {
      const mine = ++asked
      try {
        const found = ws.isOpen ? await raiseAPI.faces() : {}
        if (mine === asked) faces.value = found
      } catch {
        // The names stand there without them.
      }
    },
    { immediate: true },
  )
  return faces
}
