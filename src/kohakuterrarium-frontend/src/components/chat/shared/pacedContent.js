import { getCurrentScope, onScopeDispose, ref, watch } from "vue"

/** Longest a streamed text waits before the parsers see it again. */
export const STREAM_PACE_MS = 80

/**
 * A copy of ``content()`` that follows a streaming text at a bounded rate.
 *
 * Settled text is passed through at once. While ``streaming()`` is true the
 * copy catches up at most every ``STREAM_PACE_MS``, and not at all while the
 * document is hidden: it catches up once when the page is shown again.
 */
export function usePacedContent(content, streaming) {
  const shown = ref(content())
  let timer = null
  let waitingForShow = false

  function hidden() {
    return typeof document !== "undefined" && document.hidden === true
  }

  function catchUp() {
    timer = null
    if (streaming() && hidden()) {
      waitForShow()
      return
    }
    shown.value = content()
  }

  function onVisibility() {
    if (hidden()) return
    stopWaiting()
    shown.value = content()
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
        shown.value = text
        return
      }
      if (hidden()) {
        waitForShow()
        return
      }
      if (timer == null && !waitingForShow) timer = setTimeout(catchUp, STREAM_PACE_MS)
    },
    { flush: "sync" },
  )

  if (getCurrentScope()) onScopeDispose(cancel)
  return shown
}
