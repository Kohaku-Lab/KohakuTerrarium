/**
 * WebSockets of the page: where they go and how they log in.
 *
 * Three modes, decided by the hosts store and the path:
 *
 *   1. An absolute ``ws://`` / ``wss://`` address is used as it is.
 *   2. **Remote mode**: the active host is another address. Cookies do not
 *      travel there.
 *   3. **Same-origin mode** (default): the server that delivered the page. The
 *      browser sends the login cookie itself.
 *
 * A WebSocket has no headers, so for a host with a saved login ``openSocket``
 * first asks for a single-use ticket, which carries every login the host has.
 * The store is read per call, so it works before Pinia exists (same-origin then).
 */

import { useHostsStore } from "@/platform/hosts/hosts"
import { hostHeaders } from "@/platform/api/hostHeaders"
import { heedAddress } from "@/platform/ws/addressClosed"

const TICKET_TIMEOUT_MS = 20000

function loginHost(path) {
  if (/^wss?:\/\//.test(path)) return null
  try {
    return useHostsStore().loginHost
  } catch (_err) {
    return null
  }
}

function withParam(url, name, value) {
  return `${url}${url.includes("?") ? "&" : "?"}${name}=${encodeURIComponent(value)}`
}

/** The address of a relative ``/ws/...`` path, without a login. */
function plainUrl(host, path) {
  if (typeof window === "undefined" || /^wss?:\/\//.test(path)) return path
  if (host) return host.url.replace(/\/+$/, "").replace(/^http/, "ws") + path
  const scheme = window.location.protocol === "https:" ? "wss:" : "ws:"
  return `${scheme}//${window.location.host}${path}`
}

/** The address for a host that knows no tickets: its host token travels in it. */
function tokenUrl(host, path) {
  const url = plainUrl(host, path)
  return host?.token ? withParam(url, "token", host.token) : url
}

/** Open a WebSocket for ``path``; use it in place of ``new WebSocket``. */
export function openSocket(path, protocols) {
  const host = loginHost(path)
  const plain = !host || !(host.token || host.userToken || host.adminToken || host.pageKey)
  const socket = plain
    ? new WebSocket(plainUrl(host, path), protocols)
    : new TicketSocket(host, path, protocols)
  return host?.id === null ? heedAddress(socket) : socket
}

/** The address to open at ``host``, with a fresh ticket. */
async function ticketUrl(host, path, signal) {
  const answer = await fetch(`${host.url}/api/auth/socket-ticket`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...hostHeaders(host) },
    body: JSON.stringify({ path }),
    signal,
  })
  if (answer.status === 404 || answer.status === 405) return tokenUrl(host, path)
  if (!answer.ok) throw new Error(`socket ticket refused (${answer.status})`)
  const { ticket } = await answer.json()
  return withParam(plainUrl(host, path), "kt_ticket", ticket)
}

/** A WebSocket that is ``CONNECTING`` while its ticket is on the way. */
class TicketSocket {
  constructor(host, path, protocols) {
    this.url = plainUrl(host, path)
    this.binaryType = "blob"
    this.onopen = this.onmessage = this.onerror = this.onclose = null
    this._listeners = new Map()
    this._socket = null
    this._ended = false
    this._asking = new AbortController()
    this._start(host, path, protocols)
  }

  async _start(host, path, protocols) {
    const timer = setTimeout(() => this._asking.abort(), TICKET_TIMEOUT_MS)
    try {
      const url = await ticketUrl(host, path, this._asking.signal)
      if (this._asking.signal.aborted) throw new Error("closed")
      const socket = new WebSocket(url, protocols)
      socket.binaryType = this.binaryType
      this._socket = socket
      for (const type of ["open", "message", "error", "close"]) {
        socket[`on${type}`] = (event) => this._emit(type, event)
      }
    } catch (_err) {
      this._fail()
    } finally {
      clearTimeout(timer)
    }
  }

  _fail() {
    if (this._ended) return
    this._ended = true
    this._emit("error", new Event("error"))
    this._emit("close", { type: "close", code: 1006, reason: "", wasClean: false })
  }

  _emit(type, event) {
    this[`on${type}`]?.(event)
    for (const listener of [...(this._listeners.get(type) || [])]) {
      if (typeof listener === "function") listener.call(this, event)
      else listener.handleEvent(event)
    }
  }

  get readyState() {
    if (this._socket) return this._socket.readyState
    return this._ended ? 3 : 0
  }

  get protocol() {
    return this._socket?.protocol || ""
  }

  get bufferedAmount() {
    return this._socket?.bufferedAmount || 0
  }

  addEventListener(type, listener) {
    if (!this._listeners.has(type)) this._listeners.set(type, new Set())
    this._listeners.get(type).add(listener)
  }

  removeEventListener(type, listener) {
    this._listeners.get(type)?.delete(listener)
  }

  send(data) {
    if (!this._socket) throw new DOMException("Still connecting", "InvalidStateError")
    this._socket.send(data)
  }

  close(...args) {
    if (this._socket) return this._socket.close(...args)
    this._asking.abort()
  }
}
