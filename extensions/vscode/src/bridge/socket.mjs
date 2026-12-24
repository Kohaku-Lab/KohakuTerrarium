/** `WebSocket` of the page, held open by the extension. */

import { askedOf } from './address.mjs'

export function createSocketClass(channel, { onUnknownRoute = () => {} } = {}) {
  const open = new Map()

  channel.on('opened', ({ id, protocol }) => open.get(id)?._opened(protocol))
  channel.on('heard', ({ id, data }) => open.get(id)?._heard(data))
  channel.on('closed', ({ id, code, reason, unknownRoute }) => {
    if (unknownRoute) onUnknownRoute(unknownRoute)
    open.get(id)?._closed(code, reason)
  })

  return class PageSocket extends EventTarget {
    static CONNECTING = 0
    static OPEN = 1
    static CLOSING = 2
    static CLOSED = 3
    CONNECTING = 0
    OPEN = 1
    CLOSING = 2
    CLOSED = 3
    readyState = 0
    bufferedAmount = 0
    extensions = ''
    protocol = ''
    binaryType = 'blob'
    onopen = null
    onmessage = null
    onerror = null
    onclose = null

    constructor(address, protocols = []) {
      super()
      const url = askedOf(address)
      if (!url) throw new DOMException(`${address} is no address of a WebSocket`, 'SyntaxError')
      this.url = String(address)
      this._id = channel.newId()
      open.set(this._id, this)
      channel.tell('socket', { id: this._id, url, protocols: [protocols].flat() })
    }

    _emit(event) {
      this[`on${event.type}`]?.(event)
      this.dispatchEvent(event)
    }

    _opened(protocol) {
      this.readyState = 1
      this.protocol = protocol || ''
      this._emit(new Event('open'))
    }

    _heard(data) {
      if (this.readyState !== 1) return
      const shown = typeof data === 'string' || this.binaryType === 'arraybuffer' ? data : new Blob([data])
      this._emit(new MessageEvent('message', { data: shown }))
    }

    _closed(code, reason) {
      open.delete(this._id)
      this.readyState = 3
      if (code === 1006) this._emit(new Event('error'))
      this._emit(new CloseEvent('close', { code, reason, wasClean: code !== 1006 }))
    }

    send(data) {
      if (this.readyState === 0) throw new DOMException('Still connecting', 'InvalidStateError')
      if (this.readyState !== 1) return
      if (data instanceof Blob) void data.arrayBuffer().then((bytes) => this.send(bytes))
      else if (typeof data === 'string') channel.tell('say', { id: this._id, data })
      else {
        const bytes = ArrayBuffer.isView(data) ? data.buffer.slice(data.byteOffset, data.byteOffset + data.byteLength) : data
        channel.tell('say', { id: this._id, data: bytes })
      }
    }

    close(code, reason) {
      if (this.readyState > 1) return
      this.readyState = 2
      channel.tell('hang', { id: this._id, code, reason })
    }
  }
}
