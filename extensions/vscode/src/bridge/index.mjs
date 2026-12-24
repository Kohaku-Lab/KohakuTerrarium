/**
 * Runs before the page's own scripts: whatever the page asks of its server goes to the
 * extension. `window.ktEditor` is what the page knows of the editor around it;
 * its user is `platform/desktop/vscode/editor.js`.
 */

import { createChannel } from './channel.mjs'
import { createFetch } from './fetch.mjs'
import { saveDownloads } from './saving.mjs'
import { createSocketClass } from './socket.mjs'
import { showMedia } from './media.mjs'
import { createWorkerClass } from './worker.mjs'

const channel = createChannel(acquireVsCodeApi())
const told = JSON.parse(document.getElementById('kt-editor').textContent)
const onUnknownRoute = (version) => window.dispatchEvent(new CustomEvent('kt:unknown-route', { detail: { version } }))

// VS Code's own look of a view (font, links, pictures, scroll bars); the page has its own.
document.getElementById('_defaultStyles')?.remove()
// The page finds its place in the address, which in a webview is one of VS Code.
history.replaceState(null, '', '/')
const read = window.fetch.bind(window)
window.fetch = createFetch(channel, { onUnknownRoute })
window.WebSocket = createSocketClass(channel, { onUnknownRoute })
// What is built on it would go past the extension; its users take `fetch` when it is missing.
window.XMLHttpRequest = undefined
window.Worker = createWorkerClass({ read })
showMedia({ fetch: window.fetch })
saveDownloads(channel, { read })

// A KT that was started again may have another address and version.
channel.on('server', ({ server, version, here, app }) => {
  told.server = server
  told.app = app
  told.here = here
  told.versions = { ...told.versions, kt: version }
})

window.ktEditor = Object.freeze({
  /** `{kt, made}`: the version of the KT shown, and the one this page was made for. */
  get versions() {
    return told.versions
  },
  /** The address of that KT. */
  get server() {
    return told.server
  },
  /** Whether that KT runs on the computer whose files VS Code shows. */
  get here() {
    return told.here
  },
  /** "runs" or "gone" when it is the one of the desktop app, else "". */
  get app() {
    return told.app
  },
  language: told.language,
  /** The folder open in VS Code, or "". */
  folder: told.folder,
  tell: channel.tell,
  ask: channel.ask,
  on: channel.on,
})
