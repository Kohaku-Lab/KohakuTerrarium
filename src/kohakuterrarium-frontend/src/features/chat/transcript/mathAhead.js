import { onScopeDispose, toRaw, watch } from "vue"

import { rowText } from "@/features/chat/message/answers"
import { loadMath, mathParts, mayHoldFormula } from "@/features/chat/markdown/math"
import { notWhenIdle, whenIdle } from "@/features/chat/transcript/idle"

const hasFormula = (message) => {
  const text = rowText(message)
  return typeof text === "string" && mayHoldFormula(text)
}

/**
 * Loads what formulas need while nothing else happens, as soon as one of `messages` has a
 * formula, mounted or not: when their fonts come, the browser lays out the whole page again.
 */
export function useMathAhead(messages) {
  let waiting = null
  const look = () => {
    waiting = null
    if (!mathParts.value && toRaw(messages.value)?.some((message) => hasFormula(toRaw(message))))
      loadMath()
  }
  watch(
    () => messages.value?.length,
    (count) => {
      if (count && !mathParts.value) waiting ??= whenIdle(look)
    },
    { immediate: true },
  )
  onScopeDispose(() => waiting !== null && notWhenIdle(waiting))
}
