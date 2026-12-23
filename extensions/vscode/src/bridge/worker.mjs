/** `Worker` of the page: a webview starts one only from an address of its own, so the script is read first. */

export function createWorkerClass({ Real = window.Worker, read = window.fetch.bind(window) } = {}) {
  return class PageWorker extends EventTarget {
    onmessage = null
    onmessageerror = null
    onerror = null

    constructor(address, options) {
      super()
      this._real = null
      this._ended = false
      this._waiting = []
      void this._start(address, options)
    }

    async _start(address, options) {
      try {
        const answer = await read(address)
        if (!answer.ok) throw new Error(`${answer.status}`)
        const url = URL.createObjectURL(new Blob([await answer.text()], { type: 'text/javascript' }))
        if (this._ended) return
        this._real = new Real(url, options)
        for (const type of ['message', 'messageerror', 'error']) this._real.addEventListener(type, (event) => this._emit(event))
        for (const args of this._waiting.splice(0)) this._real.postMessage(...args)
      } catch (error) {
        this._emit(new ErrorEvent('error', { message: String(error?.message || error) }))
      }
    }

    _emit(event) {
      const again =
        event.type === 'error' ? new ErrorEvent('error', { message: event.message }) : new MessageEvent(event.type, { data: event.data })
      this[`on${event.type}`]?.(again)
      this.dispatchEvent(again)
    }

    postMessage(...args) {
      if (this._real) this._real.postMessage(...args)
      else this._waiting.push(args)
    }

    terminate() {
      this._ended = true
      this._real?.terminate()
    }
  }
}
