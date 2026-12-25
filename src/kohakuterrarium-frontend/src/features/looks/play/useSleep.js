import { onBeforeUnmount, ref, watch } from "vue"

/** How long nothing happens before a creature falls asleep. */
const SLEEPY_MS = 3 * 60_000

/**
 * `asleep`: whether nothing has happened for long; `quiet()` says whether nothing happens now.
 * At `night()` it is asleep from the start, and one that does not take `naps()` sleeps only
 * then. `wake()` counts anew.
 */
export function useSleep(quiet, { night = () => false, naps = () => true } = {}) {
  const asleep = ref(false)
  let timer = null
  const stop = () => clearTimeout(timer)
  function wake() {
    stop()
    asleep.value = false
    if (quiet() && (naps() || night())) timer = setTimeout(() => (asleep.value = true), SLEEPY_MS)
  }
  watch([quiet, night, naps], wake)
  wake()
  if (quiet() && night()) asleep.value = true
  onBeforeUnmount(stop)
  return { asleep, wake }
}
