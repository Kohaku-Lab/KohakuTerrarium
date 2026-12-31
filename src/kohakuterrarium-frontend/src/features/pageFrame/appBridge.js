/**
 * Host side of the ``kt.app`` bridge: JSON-RPC messages from one app frame.
 *
 * Only messages whose ``source`` is this frame's window are handled. An app
 * may send a message to the agent only shortly after the user interacted with
 * the frame, as the host sees it (focus moving into the frame, or the pointer
 * over it while it has focus). What the page of a file asks about the files
 * beside it goes to ``onFile(what, params)``. A page that still arrives asks ``onNext(params)``
 * for its text and tells ``onShown`` that something of it can be seen.
 */

export const INTERACTION_WINDOW_MS = 5000
export const APP_ERROR = "__error__"
/** What a page is told when it calls `kt.send` without the user. */
export const NEEDS_CLICK = "kt.send needs a recent click in the app"
/** What a page is told when `kt.send` could not go out. */
export const NOT_SENT = "not sent: the agent cannot be reached now"

export function createAppBridge({
  getFrame,
  getWidget,
  host,
  getInit,
  onError,
  onUnsent,
  onResize,
  onPointed,
  getPicture,
  openLink,
  onFile,
  onNext,
  onShown,
  now = () => Date.now(),
}) {
  let interactionAt = -Infinity
  let hovering = false
  const empty = !host

  function frameWindow() {
    return getFrame()?.contentWindow || null
  }

  // A JSON copy: reactive proxies (widget state, data) cannot be cloned into the frame.
  function post(message) {
    frameWindow()?.postMessage(JSON.parse(JSON.stringify(message)), "*")
  }

  function reply(id, result, error) {
    if (id === undefined || id === null) return
    post(error ? { jsonrpc: "2.0", id, error: { message: error } } : { jsonrpc: "2.0", id, result })
  }

  function recentlyUsed() {
    const frame = getFrame()
    const focused = frame && globalThis.document?.activeElement === frame
    return now() - interactionAt <= INTERACTION_WINDOW_MS || (focused && hovering)
  }

  function noteInteraction() {
    interactionAt = now()
  }

  function onWindowBlur() {
    setTimeout(() => {
      if (globalThis.document?.activeElement === getFrame()) noteInteraction()
    }, 0)
  }

  function setHovering(value) {
    hovering = value
    if (value && globalThis.document?.activeElement === getFrame()) noteInteraction()
  }

  function handleMessage(event) {
    const win = frameWindow()
    if (!win || event.source !== win) return false
    const msg = event.data
    if (!msg || msg.jsonrpc !== "2.0" || typeof msg.method !== "string") return false
    const params = msg.params && typeof msg.params === "object" ? msg.params : {}
    switch (msg.method) {
      case "ui/initialize":
        reply(msg.id, getInit())
        break
      case "kt/send": {
        if (empty) {
          reply(msg.id, null, "this frame has no agent to send to")
          break
        }
        const name = typeof params.name === "string" ? params.name : ""
        if (!/^[A-Za-z0-9_.:-]{1,64}$/.test(name) || name === APP_ERROR) {
          reply(msg.id, null, "invalid message name")
          break
        }
        if (!recentlyUsed()) {
          reply(msg.id, null, NEEDS_CLICK)
          break
        }
        const data =
          params.data && typeof params.data === "object" ? params.data : { value: params.data }
        if (host.send(name, data, "app") === false) {
          reply(msg.id, null, NOT_SENT)
          onUnsent?.()
          break
        }
        reply(msg.id, { ok: true })
        break
      }
      case "kt/state.set":
        if (!empty && params.patch && typeof params.patch === "object") host.setState(params.patch)
        break
      case "kt/openLink":
        if (typeof params.url === "string" && /^https?:\/\//i.test(params.url))
          openLink?.(params.url)
        break
      case "kt/picture":
        Promise.resolve(params.path)
          .then((path) => getPicture(String(path)))
          .then(
            (url) => reply(msg.id, url),
            (error) => reply(msg.id, null, error?.message || "the picture did not load"),
          )
        break
      case "kt/openFile":
      case "kt/save":
      case "kt/filesAsked":
      case "kt/fileRefused":
        onFile?.(msg.method.slice(3), params)
        break
      case "kt/next":
        onNext?.(params)
        break
      case "kt/shown":
        onShown?.()
        break
      case "kt/resize":
        if (Number.isFinite(params.height)) onResize?.(params.height)
        break
      case "kt/pointed":
        onPointed?.(params.cancelled ? null : params)
        break
      case "kt/error": {
        const message = String(params.message || "script error").slice(0, 500)
        const line = Number.isInteger(params.line) && params.line > 0 ? params.line : 0
        const from = typeof params.host === "string" ? params.host.slice(0, 253) : ""
        // A page goes on without what did not load, so whoever waits for it still does.
        const quiet = params.quiet === true
        const sent = !empty && !from && !quiet && Boolean(getWidget()?.awaiting)
        if (sent) host.send(APP_ERROR, { message, line }, "app")
        onError?.(
          message,
          line,
          sent,
          from && { host: from, closed: params.closed !== false },
          quiet,
        )
        break
      }
      default:
        reply(msg.id, null, `unknown method ${msg.method}`)
    }
    return true
  }

  function notify(method, params) {
    post({ jsonrpc: "2.0", method, params })
  }

  /** As `notify`, for plain values that may be large. */
  function hand(method, params) {
    frameWindow()?.postMessage({ jsonrpc: "2.0", method, params }, "*")
  }

  return { handleMessage, notify, hand, noteInteraction, onWindowBlur, setHovering, recentlyUsed }
}
