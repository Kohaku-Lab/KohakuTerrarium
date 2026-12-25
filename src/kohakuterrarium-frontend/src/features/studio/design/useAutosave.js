/** Writes what was changed by hand soon after it, so that nobody has to save. */

import { onBeforeUnmount, watch } from "vue"

import { useStudioCreatureStore } from "@/features/studio/store/creature"

const AFTER_MS = 700

/** `raised` is what `useRaised` returns. A change that was refused waits for the next one. */
export function useAutosave(raised) {
  const creature = useStudioCreatureStore()
  let timer = 0

  function soon() {
    clearTimeout(timer)
    if (creature.dirty && !raised.differs.value) timer = setTimeout(raised.save, AFTER_MS)
  }

  watch(() => creature.draft, soon, { deep: true })
  // What was typed while it was being written.
  watch(
    () => creature.saving,
    (saving) => {
      if (!saving && !creature.refusal && !creature.validationErrors.length) soon()
    },
  )
  onBeforeUnmount(() => clearTimeout(timer))
}
