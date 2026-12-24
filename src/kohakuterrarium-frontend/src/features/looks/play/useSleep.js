import { onBeforeUnmount, ref, watch } from "vue"

/** How long nothing happens before a creature falls asleep. */
const SLEEPY_MS = 3 * 60_000

/** `asleep`: whether nothing has happened for long; `quiet()` says whether nothing happens now. `wake()` counts anew. */
export function useSleep(quiet) {
  const asleep = ref(false)
  let timer = null
  const stop = () => clearTimeout(timer)
  function wake() {
    stop()
    asleep.value = false
    if (quiet()) timer = setTimeout(() => (asleep.value = true), SLEEPY_MS)
  }
  watch(quiet, wake, { immediate: true })
  onBeforeUnmount(stop)
  return { asleep, wake }
}
