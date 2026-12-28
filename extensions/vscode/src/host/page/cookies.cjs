/** The cookies a KT gave this extension, kept as a browser keeps them for its address. */

function read(line, now) {
  const [pair, ...rest] = line.split(';')
  const cut = pair.indexOf('=')
  const cookie = { name: pair.slice(0, cut).trim(), value: pair.slice(cut + 1).trim(), until: null }
  for (const part of rest) {
    const [key, value = ''] = part.trim().split('=')
    if (/^max-age$/i.test(key)) cookie.until = now + Number(value) * 1000
    else if (/^expires$/i.test(key) && cookie.until === null) cookie.until = Date.parse(value)
  }
  return cookie
}

class Cookies {
  /** `secrets` is the storage for secrets of VS Code; `key` the name in it. */
  constructor(secrets, key, { now = Date.now } = {}) {
    this.secrets = secrets
    this.key = key
    this.now = now
    this.byAddress = {}
    this.loaded = null
  }

  load() {
    this.loaded ??= Promise.resolve(this.secrets.get(this.key))
      .then((text) => (this.byAddress = text ? JSON.parse(text) : {}))
      .catch(() => {})
    return this.loaded
  }

  /** The `Cookie` header for `address`, or "". */
  header(address) {
    return Object.entries(this.byAddress[address] || {})
      .filter(([, { until }]) => until === null || until > this.now())
      .map(([name, { value }]) => `${name}=${value}`)
      .join('; ')
  }

  /** Keep what the `Set-Cookie` lines of an answer say. The storage may wait for a keyring to be opened. */
  take(address, lines = []) {
    if (!lines.length) return
    const now = this.now()
    const kept = { ...this.byAddress[address] }
    for (const { name, value, until } of lines.map((line) => read(line, now))) {
      if (until !== null && !(until > now)) delete kept[name]
      else kept[name] = { value, until }
    }
    this.byAddress = { ...this.byAddress, [address]: kept }
    Promise.resolve(this.secrets.store(this.key, JSON.stringify(this.byAddress))).catch(() => {})
  }
}

module.exports = { Cookies }
