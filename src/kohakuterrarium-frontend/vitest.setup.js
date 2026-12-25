// Node >= 25 exposes a `localStorage` accessor that yields undefined unless
// `--localstorage-file` is given, shadowing the jsdom implementation.
function installJsdomStorage(name) {
  if (typeof globalThis[name]?.clear === "function") return
  const storage = globalThis.jsdom?.window?.[name]
  if (!storage) return
  Object.defineProperty(globalThis, name, { value: storage, configurable: true, writable: true })
}

installJsdomStorage("localStorage")
installJsdomStorage("sessionStorage")

// Tests switch languages without waiting for a file.
const [{ LANGUAGES }, { loadLaterTexts, loadLocale }] = await Promise.all([
  import("./src/platform/i18n/languages.js"),
  import("./src/platform/i18n/locales/index.js"),
  import("./src/platform/i18n/settingsTexts.js"),
  import("./src/platform/i18n/gemsTexts.js"),
  import("./src/platform/i18n/accountsTexts.js"),
  import("./src/platform/i18n/studioTexts.js"),
  import("./src/platform/i18n/deletionTexts.js"),
])
await Promise.all(LANGUAGES.map(loadLocale))
await loadLaterTexts()

// Vue ignores a click in the millisecond in which its listener was attached. A test that
// opens something and clicks in it at once is that fast.
globalThis.window?.addEventListener("click", (event) => (event._vts = Infinity), true)

// No test reaches a network. A request that a test did not answer itself fails within
// that test, and a socket never opens, so nothing arrives after the test file has ended.
const noNetwork = (what) => new TypeError(`No network in tests: ${what}`)

if (globalThis.XMLHttpRequest) {
  // `real` as for `fetch` below.
  const real = XMLHttpRequest.prototype.send
  XMLHttpRequest.prototype.send = function send() {
    queueMicrotask(() => this.dispatchEvent(new ProgressEvent("error")))
  }
  XMLHttpRequest.prototype.send.real = real
}

// `fetch.real` is for a test with a server of its own on this computer.
globalThis.fetch = Object.assign(
  async (input) => {
    throw noNetwork(input?.url || input)
  },
  { real: globalThis.fetch },
)

class ClosedSocket extends EventTarget {
  static CONNECTING = 0
  static OPEN = 1
  static CLOSING = 2
  static CLOSED = 3

  constructor(url) {
    super()
    this.url = String(url)
    this.readyState = ClosedSocket.CONNECTING
  }

  send() {
    throw noNetwork(this.url)
  }

  close() {
    this.readyState = ClosedSocket.CLOSED
  }
}
globalThis.WebSocket = ClosedSocket
