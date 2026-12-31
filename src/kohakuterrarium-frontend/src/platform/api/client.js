/**
 * The page's HTTP client, over `fetch`.
 *
 * A request resolves to `{data, status, statusText, headers, config}` when the server
 * answers 2xx and rejects with a `RequestError` otherwise. `data` is the JSON of the
 * answer, or its text when that is no JSON. Extensions get the same answers and errors.
 *
 * What a request may say: `url`, `method`, `params`, `data`, `headers`, `timeout` in ms
 * (0: none), `signal`, `responseType` (`text`, `blob`, `arraybuffer`), `keepalive`,
 * `onUploadProgress`, which hears `{loaded, total, progress}`, `onDownloadProgress`, the
 * same for the `blob` of a good answer, `onPart`, which gets the body of one as it arrives, in the
 * place of `data`, and the `adapter` that sends it.
 */

const ACCEPT = "application/json, text/plain, */*"
const BYTES = { blob: "blob", arraybuffer: "arrayBuffer" }

/**
 * A request without a good answer. `response` is what the server said, if anything; `code` is
 * `ERR_BAD_REQUEST` or `ERR_BAD_RESPONSE` (from 500 on) with an answer, and without one
 * `ERR_NETWORK`, `ECONNABORTED` past the deadline or `ERR_CANCELED` by its `signal`.
 */
export class RequestError extends Error {
  constructor(message, code, { response, cause } = {}) {
    super(message, { cause })
    this.name = "RequestError"
    this.code = code
    if (response) Object.assign(this, { response, status: response.status })
  }
}

function addParam(query, name, value) {
  if (value === null || value === undefined) return
  if (value instanceof Date) query.append(name, value.toISOString())
  else if (typeof value !== "object") query.append(name, value)
  else {
    const list = Array.isArray(value) && !value.some((item) => item && typeof item === "object")
    for (const [key, item] of Object.entries(value))
      addParam(query, `${name}[${list ? "" : key}]`, item)
  }
}

/** `url` with `params`: an object, whose empty values are left out and whose lists are sent as `name[]` and objects as `name[key]`, or a `URLSearchParams`. */
export function withParams(url, params) {
  let query = params
  if (!(params instanceof URLSearchParams)) {
    query = new URLSearchParams()
    for (const [name, value] of Object.entries(params || {})) addParam(query, name, value)
  }
  const text = query.toString()
  return text ? `${url}${url.includes("?") ? "&" : "?"}${text}` : url
}

const isJson = (data) =>
  typeof data === "object" &&
  data !== null &&
  !ArrayBuffer.isView(data) &&
  ![ArrayBuffer, Blob, FormData, URLSearchParams].some((kind) => data instanceof kind)

/** Makes the body of `config` what is sent, and names its type. */
function encodeBody(config) {
  const typed = Object.keys(config.headers).find((name) => /^content-type$/i.test(name))
  if (isJson(config.data)) {
    config.data = JSON.stringify(config.data)
    if (!typed) config.headers["Content-Type"] = "application/json"
  } else if (typed && config.data instanceof FormData) {
    // The browser names the type together with the boundary it chose.
    delete config.headers[typed]
  }
}

/** The headers `fetch` takes: it refuses a value with a character no header can carry. */
function sendable(given) {
  const headers = new Headers({ Accept: ACCEPT })
  for (const [name, value] of Object.entries(given || {}))
    if (value !== null && value !== undefined)
      headers.set(name, String(value).replace(/[^\t -~\x80-\xff]+/g, ""))
  return headers
}

/**
 * Gives `onPart` the body of `answer` as it arrives: `{part, loaded, size, headers}`, `loaded`
 * bytes with this part of `size` in all, which is 0 when the server does not say it.
 */
async function readInParts(answer, onPart) {
  const headers = Object.fromEntries(answer.headers)
  const size = headers["content-encoding"] ? 0 : Number(headers["content-length"]) || 0
  let loaded = 0
  const give = (part) => {
    loaded += part.length
    onPart({ part, loaded, size, headers })
  }
  const reader = answer.body?.getReader()
  if (!reader) give(new Uint8Array(await answer.arrayBuffer()))
  while (reader) {
    const { done, value } = await reader.read()
    if (done) break
    give(value)
  }
  if (loaded < size) throw new TypeError("The answer was cut off")
}

async function readBody(answer, { responseType: type, onPart, onDownloadProgress }) {
  if (onPart && answer.ok) return readInParts(answer, onPart)
  if (onDownloadProgress && answer.ok && type === "blob") {
    const parts = []
    await readInParts(answer, ({ part, loaded, size: total }) => {
      parts.push(part)
      onDownloadProgress({ loaded, total, progress: total ? loaded / total : undefined })
    })
    return new Blob(parts, { type: answer.headers.get("content-type") || "" })
  }
  if (type in BYTES) return answer[BYTES[type]]()
  const text = await answer.text()
  if (type === "text") return text
  try {
    return JSON.parse(text)
  } catch {
    return text
  }
}

/** A body that is not larger comes at once. */
const AT_ONCE_BYTES = 64 * 1024

/** `answer`, whose body calls `onAnswer` with each part that comes. */
function heard(answer, onAnswer) {
  const size = Number(answer.headers.get("content-length") ?? Infinity)
  if (!onAnswer || !answer.body || size <= AT_ONCE_BYTES || !globalThis.TransformStream)
    return answer
  const { status, headers } = answer
  const telling = new TransformStream({
    transform(part, to) {
      onAnswer()
      to.enqueue(part)
    },
  })
  return new Response(answer.body.pipeThrough(telling), { status, headers })
}

const WITHOUT_BODY = [204, 205, 304]

/** `fetch` that tells `onProgress` how much of the body is sent, which only this older way can. */
function fetchTelling(url, { method, headers, body, signal }, onProgress) {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest()
    const abort = () => request.abort()
    request.open(method, url)
    request.responseType = "arraybuffer"
    headers.forEach((value, name) => request.setRequestHeader(name, value))
    request.upload.onprogress = ({ loaded, total }) =>
      onProgress({ loaded, total, progress: total ? loaded / total : undefined })
    request.onload = () => {
      const { status, statusText } = request
      const lines = request
        .getAllResponseHeaders()
        .trim()
        .split(/[\r\n]+/)
      const said = lines.filter(Boolean).map((line) => {
        const colon = line.indexOf(":")
        return [line.slice(0, colon), line.slice(colon + 1).trim()]
      })
      const content = WITHOUT_BODY.includes(status) ? null : request.response
      resolve(new Response(content, { status, statusText, headers: said }))
    }
    request.onerror = () => reject(new TypeError("Failed to send"))
    request.onabort = () => reject(new DOMException("Aborted", "AbortError"))
    request.onloadend = () => signal.removeEventListener("abort", abort)
    signal.addEventListener("abort", abort)
    request.send(body)
    if (signal.aborted) abort()
  })
}

/**
 * Sends one request; `onAnswer` is called when the server begins to answer, and with each part
 * of a large answer.
 */
export async function sendByFetch(config) {
  const { timeout, signal } = config
  const method = config.method.toUpperCase()
  const stop = new AbortController()
  const cancel = () => stop.abort()
  let late = false
  const expire = () => {
    late = true
    stop.abort()
  }
  const timer = timeout > 0 ? setTimeout(expire, timeout) : null
  if (signal?.aborted) cancel()
  signal?.addEventListener("abort", cancel)
  let response
  try {
    const url = withParams(config.url, config.params)
    const init = {
      method,
      headers: sendable(config.headers),
      // `fetch` refuses a body here, even an empty one.
      body: method === "GET" || method === "HEAD" ? undefined : config.data,
      keepalive: !!config.keepalive,
      signal: stop.signal,
    }
    // The page in VS Code has only `fetch`: there an upload is sent without telling.
    const telling = config.onUploadProgress && globalThis.XMLHttpRequest
    const answer = await (telling
      ? fetchTelling(url, init, config.onUploadProgress)
      : fetch(url, init))
    config.onAnswer?.()
    response = {
      data: await readBody(heard(answer, config.onAnswer), config),
      status: answer.status,
      statusText: answer.statusText,
      headers: Object.fromEntries(answer.headers),
    }
  } catch (cause) {
    if (late) throw new RequestError(`timeout of ${timeout}ms exceeded`, "ECONNABORTED", { cause })
    if (signal?.aborted) throw new RequestError("canceled", "ERR_CANCELED", { cause })
    throw new RequestError("Network Error", "ERR_NETWORK", { cause })
  } finally {
    clearTimeout(timer)
    signal?.removeEventListener("abort", cancel)
  }
  const { status } = response
  if (status >= 200 && status < 300) return response
  const code = status < 500 ? "ERR_BAD_REQUEST" : "ERR_BAD_RESPONSE"
  throw new RequestError(`Request failed with status code ${status}`, code, { response })
}

/** `config` with what `given` says; the caller's own objects stay as they are. */
function merged(config, given) {
  const own = { ...config }
  for (const [name, value] of Object.entries(given)) if (value !== undefined) own[name] = value
  own.headers = { ...own.headers }
  own.method = (own.method || "get").toLowerCase()
  return own
}

/**
 * A client whose requests begin with `defaults`. Its request interceptors get the config of
 * each request and return it; its response interceptors are pairs as for `then`.
 */
export function createClient(defaults = {}) {
  const asked = []
  const answered = []

  async function send(config) {
    encodeBody(config)
    try {
      return Object.assign(await config.adapter(config), { config })
    } catch (error) {
      throw Object.assign(error, { config })
    }
  }

  const client = {
    defaults: { adapter: sendByFetch, timeout: 0, ...defaults },
    interceptors: {
      request: { use: (change) => asked.push(change) },
      response: { use: (done, failed) => answered.push([done, failed]) },
    },
    async request(given) {
      let config = merged(client.defaults, given)
      for (const change of asked) config = await change(config)
      let answer = send(config)
      for (const pair of answered) answer = answer.then(...pair)
      return answer
    },
  }
  for (const method of ["get", "delete"])
    client[method] = (url, config) => client.request({ ...config, method, url })
  for (const method of ["post", "put", "patch"])
    client[method] = (url, data, config) => client.request({ ...config, method, url, data })
  return client
}

/** Sends to the address it is given, with no login and nothing around it. */
export default createClient()
