import { computed, ref, watch } from "vue"

import { useNow } from "@/platform/time/useNow"

const SAID_AFTER_S = 10

/**
 * Seconds since the last news while `working()`, or 0 when there was some lately.
 * `news()` is another value whenever something was heard.
 */
export function useQuiet(working, news) {
  const now = useNow(1000)
  const heard = ref(Date.now())
  watch([working, news], () => {
    heard.value = now.value = Date.now()
  })
  return computed(() => {
    const seconds = Math.floor((now.value - heard.value) / 1000)
    return working() && seconds >= SAID_AFTER_S ? seconds : 0
  })
}
