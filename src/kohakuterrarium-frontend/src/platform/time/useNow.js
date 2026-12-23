import { onMounted, onUnmounted, ref } from "vue"

import { createVisibilityInterval } from "@/platform/time/useVisibilityInterval"

/** The time as a ref, moved on every `everyMs` while the page is visible, for labels like "3m ago". */
export function useNow(everyMs) {
  const now = ref(Date.now())
  const ticker = createVisibilityInterval(() => {
    now.value = Date.now()
  }, everyMs)
  onMounted(() => ticker.start())
  onUnmounted(() => ticker.stop())
  return now
}
