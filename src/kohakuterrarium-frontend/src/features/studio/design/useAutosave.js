/** Writes what was changed by hand soon after it, or as the page is left, so that nobody has to save. */

import { onBeforeUnmount, watch } from "vue"

import { useStudioCreatureStore } from "@/features/studio/store/creature"

const AFTER_MS = 700
const AGAIN_MS = 5000

/** Whether what went wrong can pass by itself: no answer, a full disk, a file in use. */
function canPass(refusal) {
  const status = refusal.status ?? refusal.response?.status
  return !status || status >= 500
}

/**
 * `raised` is what `useRaised` returns. A save that the server could not do is tried again;
 * a change that it does not take waits for the next one.
 */
export function useAutosave(raised) {
  const creature = useStudioCreatureStore()
  let timer = 0

  function saveIn(ms) {
    clearTimeout(timer)
    if (creature.dirty && !raised.differs.value) timer = setTimeout(raised.save, ms)
  }

  watch(
    () => creature.draft,
    () => saveIn(AFTER_MS),
    { deep: true },
  )
  // What was typed while it was being written.
  watch(
    () => creature.saving,
    (saving) => {
      if (saving || creature.validationErrors.length) return
      if (!creature.refusal) saveIn(AFTER_MS)
      else if (canPass(creature.refusal)) saveIn(AGAIN_MS)
    },
  )
  onBeforeUnmount(() => {
    clearTimeout(timer)
    if (creature.dirty && !creature.saving && !raised.differs.value)
      void creature.save({ leaving: true })
  })
}
