import { computed, onBeforeUnmount, toValue, watch } from "vue"

import { loadKept } from "@/features/pointing/lessons/kept"
import { LESSONS, beginByItself, isPending, mayBegin } from "@/features/pointing/lessons/lessons"
import { loadSetup, setup } from "@/state/setup/state"

const LOOK_MS = 500
// The page stands still for this many looks before anything opens over it.
const LOOKS = 3

/** The page that calls this opens lesson `id` once by itself, while `busy` does not hold; one that `asks` waits for the answer. */
export function useLesson(id, { busy = false } = {}) {
  let timer = 0
  let quiet = 0
  const pending = computed(() => !LESSONS[id].asks && isPending(id))

  function look() {
    void loadKept()
    if (!setup.view && !setup.failed) void loadSetup()
    quiet = mayBegin(id) && !toValue(busy) ? quiet + 1 : 0
    if (quiet >= LOOKS) void beginByItself(id)
  }

  watch(
    pending,
    (now) => {
      clearInterval(timer)
      quiet = 0
      if (now) timer = setInterval(look, LOOK_MS)
    },
    { immediate: true },
  )
  onBeforeUnmount(() => clearInterval(timer))
}
