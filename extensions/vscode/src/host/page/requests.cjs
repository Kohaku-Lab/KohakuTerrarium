/** Carries the requests and WebSockets of one page to KT and back. */

const http = require('node:http')
const https = require('node:https')
const WebSocket = require('ws')

const { credentials } = require('../connect/app.cjs')
const { probeCapabilities } = require('../connect/local.cjs')
const { supported } = require('../connect/search.cjs')

const UNKNOWN_ROUTE = 'x-kt-unknown-route'
// Those of the connection between this extension and KT are its own.
const NOT_PASSED_ON = /^(host|origin|referer|cookie|connection|content-length|accept-encoding|transfer-encoding|keep-alive|sec-.*)$/i
const NOT_PASSED_BACK = /^(set-cookie|connection|keep-alive|transfer-encoding|content-length)$/i
// Bytes on their way to the page before a source is asked to wait.
const MOST_UNDERWAY = 4 * 1024 * 1024

const bytesOf = (buffer) => buffer.buffer.slice(buffer.byteOffset, buffer.byteOffset + buffer.byteLength)
const isPath = (url) => url.startsWith('/')
const PROBE_MS = 10_000

const asking = new Map()
/** Whether a KT answers at `origin` now; requests of the same moment share the question. */
function isKt(origin) {
  if (!asking.has(origin)) {
    const answer = probeCapabilities(origin, PROBE_MS)
      .then(supported, () => false)
      .finally(() => asking.delete(origin))
    asking.set(origin, answer)
  }
  return asking.get(origin)
}

class PageRequests {
  /**
   * `connect()` resolves to `{endpoint, token, pass}` of KT and `lost(connection)` says that
   * it did not answer. `post(message)` resolves once the page has the message.
   */
  constructor({ connect, lost, cookies, post }) {
    this.connect = connect
    this.lost = lost
    this.cookies = cookies
    this.post = post
    this.requests = new Map()
    this.sockets = new Map()
    this.underway = 0
    this.waiting = new Set()
  }

  /** Take a message of the page; false when it is none of these. */
  handle(message) {
    switch (message.kt) {
      case 'fetch':
        void this.fetch(message)
        return true
      case 'drop':
        this.requests.get(message.id)?.destroy()
        this.requests.delete(message.id)
        return true
      case 'socket':
        void this.open(message)
        return true
      case 'say':
        this.sockets.get(message.id)?.send(message.data)
        return true
      case 'hang':
        this.sockets.get(message.id)?.close(message.code, message.reason)
        return true
      default:
        return false
    }
  }

  /** Send bytes to the page, and let `source` wait while too many are underway. */
  async pass(message, size, source) {
    this.underway += size
    if (this.underway > MOST_UNDERWAY) {
      source.pause()
      this.waiting.add(source)
    }
    await this.post(message)
    this.underway -= size
    if (this.underway > MOST_UNDERWAY / 2) return
    for (const one of this.waiting) one.resume()
    this.waiting.clear()
  }

  /**
   * Where `url` of the page leads, with what KT has to know of the sender. A whole
   * address is one of another KT the user added; nothing else is asked for the page.
   */
  async target(url, headers = {}) {
    if (!isPath(url)) {
      const { origin } = new URL(url.replace(/^ws/i, 'http'))
      if (!(await isKt(origin))) throw Error(`${origin} is no KohakuTerrarium`)
      return { url, headers, own: null }
    }
    const connection = await this.connect()
    await this.cookies.load()
    const cookie = this.cookies.header(connection.endpoint)
    return {
      url: connection.endpoint + url,
      own: connection,
      headers: {
        ...headers,
        ...credentials(connection),
        ...(cookie ? { Cookie: cookie } : {}),
      },
    }
  }

  /** Carry out a request; `again` when the desktop app, started anew, asked for a new pass. */
  async fetch({ id, url, method, headers, body }, again = false) {
    // A place for a drop that comes before the request is on its way.
    const early = { gone: false, destroy: () => (early.gone = true) }
    this.requests.set(id, early)
    let own = null
    const fail = (error) => {
      if (this.requests.delete(id)) void this.post({ kt: 'fail', id, message: error.message })
    }
    try {
      const passed = Object.fromEntries((headers || []).filter(([name]) => !NOT_PASSED_ON.test(name)))
      const target = await this.target(url, passed)
      own = target.own
      if (early.gone) return
      const { request: start } = target.url.startsWith('https:') ? https : http
      const request = start(target.url, { method, headers: target.headers })
      this.requests.set(id, request)
      request.on('response', async (answer) => {
        if (again || !own?.pass || answer.headers['x-auth-required'] !== 'launch') return this.answer(id, answer, own).catch(fail)
        answer.resume()
        await this.lost(own)
        if (this.requests.has(id)) void this.fetch({ id, url, method, headers, body }, true)
      })
      request.on('error', (error) => {
        if (own && /^(ECONNREFUSED|ENOTFOUND)$/.test(error.code)) this.lost(own)
        fail(error)
      })
      request.end(body?.byteLength ? Buffer.from(body) : undefined)
    } catch (error) {
      fail(error)
    }
  }

  async answer(id, answer, own) {
    const headers = []
    for (const [name, value] of Object.entries(answer.headers)) if (!NOT_PASSED_BACK.test(name)) headers.push([name, String(value)])
    if (own) await this.cookies.take(own.endpoint, answer.headers['set-cookie'])
    void this.post({ kt: 'head', id, status: answer.statusCode, statusText: answer.statusMessage, headers })
    answer.on('data', (chunk) => void this.pass({ kt: 'part', id, data: bytesOf(chunk) }, chunk.length, answer))
    answer.on('end', () => this.requests.delete(id) && void this.post({ kt: 'end', id }))
    answer.on('error', (error) => this.requests.delete(id) && void this.post({ kt: 'fail', id, message: error.message }))
  }

  async open({ id, url, protocols }) {
    const early = { gone: false, close: () => (early.gone = true), terminate: () => (early.gone = true), send() {} }
    this.sockets.set(id, early)
    let unknownRoute = ''
    const closed = (code, reason = '') => {
      if (this.sockets.delete(id)) void this.post({ kt: 'closed', id, code, reason, unknownRoute })
    }
    try {
      const target = await this.target(url)
      if (early.gone) return closed(1006)
      const socket = new WebSocket(target.url.replace(/^http/, 'ws'), protocols, { headers: target.headers, perMessageDeflate: false })
      this.sockets.set(id, socket)
      socket.on('open', () => void this.post({ kt: 'opened', id, protocol: socket.protocol }))
      socket.on('message', (data, isBinary) =>
        this.pass({ kt: 'heard', id, data: isBinary ? bytesOf(data) : data.toString() }, data.length, socket),
      )
      socket.on('unexpected-response', (_request, answer) => {
        unknownRoute = answer.headers[UNKNOWN_ROUTE] || ''
        answer.resume()
        // The page tries again by itself, then with a new pass.
        if (target.own?.pass && answer.statusCode === 403) void this.lost(target.own)
        socket.terminate()
        closed(1006)
      })
      socket.on('error', (error) => target.own && error.code === 'ECONNREFUSED' && this.lost(target.own))
      socket.on('close', (code, reason) => closed(code, reason.toString()))
    } catch {
      closed(1006)
    }
  }

  dispose() {
    for (const request of this.requests.values()) request.destroy()
    for (const socket of this.sockets.values()) socket.terminate()
    this.requests.clear()
    this.sockets.clear()
  }
}

module.exports = { PageRequests }
