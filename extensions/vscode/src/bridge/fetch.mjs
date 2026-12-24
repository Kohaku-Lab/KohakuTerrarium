/** `fetch` of the page, answered by the extension. */

import { askedOf } from './address.mjs'

export const UNKNOWN_ROUTE = 'x-kt-unknown-route'
const NO_BODY = [101, 204, 205, 304]

export function createFetch(channel, { real = window.fetch.bind(window), onUnknownRoute = () => {} } = {}) {
  const running = new Map()

  channel.on('head', ({ id, status, statusText, headers }) => running.get(id)?.head(status, statusText, headers))
  channel.on('part', ({ id, data }) => running.get(id)?.part(data))
  channel.on('end', ({ id }) => running.get(id)?.end())
  channel.on('fail', ({ id, message }) => running.get(id)?.fail(new TypeError(message)))

  return async function fetch(input, init) {
    const address = input instanceof Request ? input.url : String(input)
    const asked = askedOf(address)
    if (!asked) return real(input, init)
    // The address of a webview is none a Request takes everywhere, so it gets a stand-in.
    const request = input instanceof Request ? new Request(input, init) : new Request('https://kt.invalid/', init)
    request.signal.throwIfAborted()
    const body = ['GET', 'HEAD'].includes(request.method) ? undefined : await request.arrayBuffer()
    request.signal.throwIfAborted()

    const id = channel.newId()
    return new Promise((resolve, reject) => {
      let source = null
      const finish = () => {
        running.delete(id)
        request.signal.removeEventListener('abort', abort)
      }
      const fail = (error) => {
        finish()
        reject(error)
        source?.error(error)
      }
      const drop = () => {
        finish()
        channel.tell('drop', { id })
      }
      const abort = () => {
        drop()
        const reason = request.signal.reason
        reject(reason)
        source?.error(reason)
      }
      const stream = new ReadableStream({ start: (controller) => (source = controller), cancel: drop })
      running.set(id, {
        head(status, statusText, headers) {
          const answer = new Response(NO_BODY.includes(status) || request.method === 'HEAD' ? null : stream, {
            status,
            statusText,
            headers,
          })
          Object.defineProperty(answer, 'url', { value: address })
          const version = answer.headers.get(UNKNOWN_ROUTE)
          if (version) onUnknownRoute(version)
          resolve(answer)
        },
        part: (data) => source.enqueue(new Uint8Array(data)),
        end() {
          finish()
          source.close()
        },
        fail,
      })
      request.signal.addEventListener('abort', abort)
      channel.tell('fetch', { id, url: asked, method: request.method, headers: [...request.headers], body })
    })
  }
}
