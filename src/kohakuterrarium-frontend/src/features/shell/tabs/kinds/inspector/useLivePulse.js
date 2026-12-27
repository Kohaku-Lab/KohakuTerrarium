import { onMounted, onUnmounted, watch } from "vue"

import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

// What a message says is in the record a moment after it is on the screen.
const SETTLES_MS = 1000
// Between two readings at least so long, and so many times what the last one took, up to a limit.
const PAUSE_MS = 2000
const PAUSE_TIMES = 3
const LONGEST_MS = 10000

/**
 * Has a running session read on while the page is in view: `read(settled)` runs a moment after
 * there is news, then again and again as long as somebody works, and once more at the end, with
 * `settled` true. `news` changes with everything that happens, `works` tells whether anybody is
 * at work, and `kinds` are those of the server's changes that count as news too. A `read` that
 * gives false or throws is run again by itself, after twice the pause each time.
 */
export function useLivePulse({ news, works, kinds, read }) {
  let timer = null
  let next = 0
  let reads = false
  let owed = false
  let failures = 0
  let ended = false

  function ask() {
    owed = true
    if (timer || reads || ended || document.visibilityState === "hidden") return
    timer = setTimeout(pulse, Math.max(SETTLES_MS, next - Date.now()))
  }

  async function pulse() {
    timer = null
    if (document.visibilityState === "hidden") return
    owed = false
    reads = true
    const began = Date.now()
    const done = await Promise.resolve(read(!works())).catch(() => false)
    failures = done === false ? failures + 1 : 0
    reads = false
    const now = Date.now()
    const pause = Math.max(PAUSE_MS * 2 ** Math.min(failures, 8), PAUSE_TIMES * (now - began))
    next = now + Math.min(LONGEST_MS, pause)
    if (owed || failures || works()) ask()
  }

  const seen = () => owed && ask()
  watch(news, ask)
  useServerChanged(kinds, ask)
  onMounted(() => document.addEventListener("visibilitychange", seen))
  onUnmounted(() => {
    document.removeEventListener("visibilitychange", seen)
    clearTimeout(timer)
    // A reading that is still under way starts no other one.
    ended = true
  })
}
