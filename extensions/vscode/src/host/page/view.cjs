/** Shows KT's page in a webview, in the side bar or as a tab of the editor. */

const crypto = require('node:crypto')
const path = require('node:path')

const { noteHtml, pageHtml } = require('./html.cjs')
const { PageRequests } = require('./requests.cjs')
const { save } = require('./saving.cjs')

/** The folder this window works in, or "" when it has none on this computer. */
function folderOf({ workspace }) {
  const [first] = workspace.workspaceFolders || []
  return first?.uri.scheme === 'file' ? first.uri.fsPath : ''
}

const WEB_ADDRESS = /^(https?|mailto):/i

/**
 * `connection` and `cookies` are shared by every page; `editor` answers what a page asks of
 * the editor (`editor/`); `made` is the version of KT this package's page belongs to.
 */
class Pages {
  constructor({ vscode, extensionUri, connection, cookies, editor, made, t }) {
    Object.assign(this, { vscode, extensionUri, connection, cookies, editor, made, t })
    this.dist = vscode.Uri.joinPath(extensionUri, 'dist')
    this.shown = new Set()
  }

  options() {
    return { enableScripts: true, localResourceRoots: [this.dist] }
  }

  /** Show the page in `view`, a view or a panel, until it is closed. */
  attach(view) {
    const page = new Page(this, view)
    this.shown.add(page)
    const parts = [
      view.webview.onDidReceiveMessage((message) => page.take(message)),
      view.onDidDispose(() => {
        page.dispose()
        this.shown.delete(page)
        for (const part of parts) part.dispose()
      }),
    ]
    view.webview.options = this.options()
    void page.show()
    return page
  }

  /** Look for KT again and load every page anew. */
  reload() {
    this.connection.again()
    for (const page of this.shown) void page.show()
  }
}

class Page {
  constructor(pages, view) {
    this.pages = pages
    this.view = view
    this.turn = 0
    this.requests = null
    // Whether the page is up and listens.
    this.listens = false
    // The address of the KT the page was last told of.
    this.server = ''
  }

  /** Tell the page something; resolves when it has it. */
  async post(message) {
    try {
      await this.view.webview.postMessage(message)
    } catch {
      /* the view was closed meanwhile */
    }
  }

  /** The KT to ask; the page hears of it when it is at another address than before. */
  async connect() {
    const connection = await this.pages.connection.current()
    const { endpoint, version } = connection
    if (this.server !== endpoint) {
      this.server = endpoint
      void this.post({ kt: 'server', server: endpoint, version })
    }
    return connection
  }

  async show() {
    const turn = ++this.turn
    const { connection, cookies, made, t, dist, vscode } = this.pages
    const { webview } = this.view
    this.requests?.dispose()
    this.listens = false
    this.requests = new PageRequests({
      connect: () => this.connect(),
      lost: (one) => connection.lost(one),
      cookies,
      post: (message) => this.post(message),
    })
    const nonce = crypto.randomBytes(16).toString('hex')
    let html
    try {
      const { endpoint, version } = await connection.current()
      this.server = endpoint
      html = await pageHtml({
        folder: path.join(dist.fsPath, 'page'),
        fileUri: (...parts) => String(webview.asWebviewUri(vscode.Uri.joinPath(dist, ...parts))),
        source: webview.cspSource,
        // A document that is the same as the last one would not load again.
        told: {
          versions: { kt: version, made },
          server: endpoint,
          language: vscode.env.language,
          folder: folderOf(vscode),
          turn: nonce,
        },
      })
    } catch (error) {
      console.error('KohakuTerrarium: no page to show', error)
      html = noteHtml({
        nonce,
        lines: [t('No running KohakuTerrarium was found on this computer.'), t('Start it in a terminal with: {0}', 'kt serve start')],
        buttons: [{ id: 'reload', text: t('Try again') }],
      })
    }
    if (turn === this.turn) webview.html = html
  }

  async take(message) {
    if (!message || typeof message.kt !== 'string' || this.requests?.handle(message)) return
    const { vscode, editor, t } = this.pages
    switch (message.kt) {
      case 'reload':
        this.pages.connection.again()
        return this.show()
      case 'listens':
        this.listens = true
        return editor.joined(this)
      case 'browse':
        if (WEB_ADDRESS.test(message.url)) await vscode.env.openExternal(vscode.Uri.parse(message.url, true))
        return
      case 'save':
        return save({ vscode, t, target: (url) => this.requests.target(url) }, message)
      default: {
        const value = await editor.take(this, message)
        if (message.id) await this.post({ kt: 'answer', id: message.id, value })
      }
    }
  }

  dispose() {
    this.turn++
    this.listens = false
    this.requests?.dispose()
    this.pages.editor.left(this)
  }
}

module.exports = { Pages }
