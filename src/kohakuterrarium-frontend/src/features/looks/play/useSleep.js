import { onBeforeUnmount, ref, watch } from "vue"

/** How long nothing happens before a creature falls asleep. */
const SLEEPY_MS = 3 * 60_000

/** Whether nothing has happened for long; `quiet()` says whether nothing happens now. */
export function useSleep(quiet) {
  const asleep = ref(false)
  let timer = null
  const stop = () => clearTimeout(timer)
  watch(
    quiet,
    (now) => {
      stop()
      asleep.value = false
      if (now) timer = setTimeout(() => (asleep.value = true), SLEEPY_MS)
    },
    { immediate: true },
  )
  onBeforeUnmount(stop)
  return asleep
}
