import {
  getCurrentScope,
  hasInjectionContext,
  inject,
  nextTick,
  onScopeDispose,
  ref,
  watch,
} from "vue"

/** Under this a conversation provides a ref: whether another tab of its session stands before it. */
export const BEHIND_TAB = Symbol("behind a tab")

/** Shortest time from one look of the parsers at a streamed text to the next. */
export const STREAM_PACE_MS = 16
/** Longest that wait grows to for a reply that is slow to draw. */
export const STREAM_PACE_MAX_MS = 1000
// A catch-up may spend at most one part in this many of the stream's time drawing.
const DRAW_SHARE = 4

/**
 * A copy of ``content()`` that follows a streaming text at a bounded rate.
 *
 * Settled text is passed through at once. While ``streaming()`` is true the
 * copy catches up at once after a pause, else at most every ``STREAM_PACE_MS``,
 * less often the longer the last catch-up took to draw, and not at all while the
 * document is hidden or the conversation is behind another tab: it catches up once
 * when it is shown again.
 */
export function usePacedContent(content, streaming) {
  const shown = ref(content())
  const behindTab = hasInjectionContext() ? inject(BEHIND_TAB, null) : null
  let timer = null
  let waitingForShow = false
  let pace = STREAM_PACE_MS
  let shownAt = -Infinity

  function show() {
    const started = (shownAt = performance.now())
    shown.value = content()
    // The reply is redrawn before the next tick resolves.
    nextTick(() => {
      const drawn = performance.now() - started
      pace = Math.min(STREAM_PACE_MAX_MS, Math.max(STREAM_PACE_MS, drawn * DRAW_SHARE))
    })
  }

  function hidden() {
    return !!behindTab?.value || (typeof document !== "undefined" && document.hidden === true)
  }

  function catchUp() {
    timer = null
    if (streaming() && hidden()) {
      waitForShow()
      return
    }
    show()
  }

  function onVisibility() {
    if (hidden()) return
    stopWaiting()
    show()
  }

  function waitForShow() {
    if (waitingForShow) return
    waitingForShow = true
    document.addEventListener("visibilitychange", onVisibility)
  }

  function stopWaiting() {
    if (!waitingForShow) return
    waitingForShow = false
    document.removeEventListener("visibilitychange", onVisibility)
  }

  function cancel() {
    if (timer != null) clearTimeout(timer)
    timer = null
    stopWaiting()
  }

  watch(
    () => [content(), streaming()],
    ([text, live]) => {
      if (!live) {
        cancel()
        pace = STREAM_PACE_MS
        shown.value = text
        return
      }
      if (hidden()) {
        waitForShow()
        return
      }
      if (timer == null && !waitingForShow)
        timer = setTimeout(catchUp, Math.max(0, shownAt + pace - performance.now()))
    },
    { flush: "sync" },
  )

  if (behindTab) watch(behindTab, () => waitingForShow && onVisibility(), { flush: "sync" })
  if (getCurrentScope()) onScopeDispose(cancel)
  return shown
}
