/** Stop appears where Send was, so the second tap of a double tap must not reach it. */

const SETTLE_MS = 700

/** `{ send, stop }` over the given two; `narrow` is a ref: the buttons share one place. */
export function useStopBesideSend(narrow, { send, stop }) {
  let sentAt = 0
  return {
    send() {
      sentAt = Date.now()
      return send()
    },
    stop() {
      if (!narrow.value || Date.now() - sentAt > SETTLE_MS) stop()
    },
  }
}
