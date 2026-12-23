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
 * the editor (`editor/`), `status` shows what goes on in KT, `help` speaks while there is no KT, and `made` is the version
 * of KT this package's page belongs to.
 */
class Pages {
  constructor({ vscode, extensionUri, connection, cookies, editor, status, help, made, t }) {
    Object.assign(this, { vscode, extensionUri, connection, cookies, editor, status, help, made, t })
    this.dist = vscode.Uri.joinPath(extensionUri, 'dist')
    this.shown = new Set()
  }

  options() {
    return { enableScripts: true, localResourceRoots: [this.dist, this.vscode.Uri.joinPath(this.extensionUri, 'media')] }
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
    void page.show({ mayStart: true })
    return page
  }

  /** Look for KT again and load every page anew; `start` as in `Page.show`. */
  reload(start = {}) {
    this.connection.again()
    for (const page of this.shown) void page.show(start)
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
    // Whether the view shows a word of `help` in place of the page.
    this.noted = false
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
    const { endpoint, version, here } = connection
    if (this.server !== endpoint) {
      this.server = endpoint
      void this.post({ kt: 'server', server: endpoint, version, here })
    }
    return connection
  }

  /**
   * The KT to show. With `mayStart` one is started when there is none, and with
   * `mustStart` also when another one, of another computer, answers here.
   */
  async reach({ mayStart = false, mustStart = false }, say) {
    const { connection, help } = this.pages
    if (!mustStart)
      try {
        return await connection.current()
      } catch (error) {
        if (!mayStart || !help.mayStart(error)) throw error
      }
    say(help.waiting())
    try {
      if (!(await help.start())) throw Object.assign(Error('KT is not installed'), { code: 'KT_NOT_RUNNING' })
    } catch (error) {
      throw Object.assign(error, { failedStart: error.code !== 'KT_NOT_RUNNING' })
    }
    connection.again()
    return connection.current()
  }

  async show(start = {}) {
    const turn = ++this.turn
    const { connection, cookies, extensionUri, help, made, dist, vscode } = this.pages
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
    this.noted = false
    const note = (about) => {
      this.noted = true
      return noteHtml({
        ...about,
        nonce,
        source: webview.cspSource,
        picture: String(webview.asWebviewUri(vscode.Uri.joinPath(extensionUri, 'media', 'kohaku-icon.png'))),
      })
    }
    let html
    try {
      const { endpoint, version, here } = await this.reach(start, (about) => {
        if (turn === this.turn) webview.html = note(about)
      })
      this.server = endpoint
      this.noted = false
      html = await pageHtml({
        folder: path.join(dist.fsPath, 'page'),
        fileUri: (...parts) => String(webview.asWebviewUri(vscode.Uri.joinPath(dist, ...parts))),
        source: webview.cspSource,
        // A document that is the same as the last one would not load again.
        told: {
          versions: { kt: version, made },
          server: endpoint,
          here,
          language: vscode.env.language,
          folder: folderOf(vscode),
          turn: nonce,
        },
      })
    } catch (error) {
      html = note(await help.about(error, error))
    }
    if (turn === this.turn) webview.html = html
  }

  async take(message) {
    if (!message || typeof message.kt !== 'string' || this.requests?.handle(message)) return
    const { vscode, editor, t } = this.pages
    switch (message.kt) {
      case 'reload':
        this.pages.connection.again()
        return this.show({ mayStart: true })
      case 'start':
        return this.pages.reload({ mustStart: true })
      case 'listens':
        this.listens = true
        this.pages.status.joined(this)
        return editor.joined(this)
      case 'browse':
        if (WEB_ADDRESS.test(message.url)) await vscode.env.openExternal(vscode.Uri.parse(message.url, true))
        return
      case 'save':
        return save({ vscode, t, target: (url) => this.requests.target(url) }, message)
      default: {
        if (this.noted) return this.pages.help.press(message.kt)
        if (this.pages.status.take(this, message)) return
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
    this.pages.status.left(this)
  }
}

module.exports = { Pages }
