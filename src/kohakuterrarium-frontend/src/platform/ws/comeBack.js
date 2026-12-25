/**
 * When a connection that was lost is tried again: sooner at first and more seldom later,
 * and at once when the reason to wait is over, because the server answers again or the
 * user signed in.
 */

import { effectScope } from "vue"

import { useAuthStore } from "@/platform/hosts/auth"
import { lastingWatch } from "@/platform/reactivity/lastingWatch"
import { linkChecks } from "@/platform/ws/serverSilent"

/** One that ends sooner, without a word, was not good: the next one waits longer. */
const STEADY_MS = 5000

/**
 * @param {() => void} again  opens it once more
 * @param {{ least: number, most: number }} wait  the first wait and the longest one, in ms
 */
export function comeBack(again, { least, most }) {
  let ms = least
  let timer = null
  let scope = null

  function stop() {
    clearTimeout(timer)
    timer = null
    scope?.stop()
    scope = null
  }

  function go() {
    stop()
    again()
  }

  return {
    /** Wait and try again, or do it `soon`; nothing happens while it waits already. */
    later({ soon = false } = {}) {
      if (timer) return
      timer = setTimeout(go, soon ? 0 : ms)
      ms = Math.min(ms * 2, most)
      scope = effectScope(true)
      scope.run(() => {
        const auth = useAuthStore()
        lastingWatch(linkChecks, go, { flush: "sync" })
        lastingWatch(
          () => auth.gate,
          (gate) => gate || go(),
        )
      })
    },
    /** Try now instead of later. */
    now: () => timer && go(),
    stop,
    waits: () => timer !== null,
    /** The connection was good: the next wait is a short one. */
    good: () => void (ms = least),
    /** It ends now and was open since `openedAt`, 0 for never. */
    ended(openedAt) {
      if (openedAt && Date.now() - openedAt >= STEADY_MS) ms = least
    },
  }
}
