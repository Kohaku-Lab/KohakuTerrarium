import { onBeforeUnmount, onMounted, ref } from "vue"

// A second tap of a double tap lands within this time.
export const SETTLE_MS = 700

// Shared: a question that comes or goes moves the others under the finger.
const ready = ref(true)
let timer

/** Make the answers of every question do nothing for a moment. */
export function holdAnswers() {
  ready.value = false
  clearTimeout(timer)
  timer = setTimeout(() => (ready.value = true), SETTLE_MS)
}

/**
 * For a view that shows a question: `guard(fn)` runs `fn` unless a question
 * appeared, left or was tapped just before. `ready` tells whether it would.
 */
export function useSettledTap() {
  onMounted(holdAnswers)
  onBeforeUnmount(holdAnswers)
  function guard(fn) {
    if (!ready.value) return
    holdAnswers()
    fn()
  }
  return { ready, guard }
}
