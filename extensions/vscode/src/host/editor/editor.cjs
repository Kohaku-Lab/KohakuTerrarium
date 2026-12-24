/** What VS Code's editor and the pages of KT have to do with each other. */

const { ChangeMarks } = require('./marks.cjs')
const { OpenFile, isFile, placeOf } = require('./place.cjs')

class Editor {
  constructor(vscode, { t, focusView }) {
    this.vscode = vscode
    this.t = t
    this.focusView = focusView
    this.pages = new Set()
    // The page the user used last speaks for the others.
    this.latest = null
    this.held = []
    this.openFile = new OpenFile(vscode, (file) => this.tellAll({ kt: 'open-file', file }))
    this.marks = new ChangeMarks(vscode, (message) => this.latest?.post(message), { t })
  }

  tellAll(message) {
    for (const page of this.pages) void page.post(message)
  }

  /** `page` listens from now on. */
  joined(page) {
    this.pages.add(page)
    this.latest = page
    void page.post({ kt: 'open-file', file: this.openFile.now() })
    for (const message of this.held.splice(0)) void page.post(message)
  }

  left(page) {
    this.pages.delete(page)
    if (this.latest !== page) return
    this.latest = [...this.pages].at(-1) || null
    this.marks.watch([])
  }

  /** Tell the page, once there is one. */
  async bring(message) {
    if (this.latest) void this.latest.post(message)
    else this.held.push(message)
    await this.focusView()
  }

  /** Ask about the lines or file of the editor; with `say` these words go out at once. */
  async ask(say = null, range = null) {
    const editor = this.vscode.window.activeTextEditor
    if (!editor || !isFile(editor.document)) return
    const selection = range ? new this.vscode.Selection(range.start, range.end) : editor.selection
    await this.bring({ kt: 'ask', file: placeOf(editor, selection), say })
  }

  /** Have the selected lines repaired, or a reported problem: its `range` and the words `said` of it. A menu gives the file instead. */
  async fix(range, said) {
    if (range instanceof this.vscode.Range) await this.ask({ what: 'fix', about: said }, range)
    else await this.ask({ what: 'fix' })
  }

  /** Answer what `page` asks of the editor. */
  async take(page, message) {
    switch (message.kt) {
      case 'used':
        this.latest = page
        return true
      case 'show-file':
        return this.showFile(page, message)
      case 'watch':
        if (page === this.latest) this.marks.watch(message.paths)
        return true
      case 'marks':
        this.marks.mark(message)
        return true
      case 'put-text':
        return this.putText(message)
      case 'show-html':
        return this.showHtml(message)
      default:
        return null
    }
  }

  /** Open a file at its lines beside the page; false when there is none. */
  async showFile(page, { path, line, endLine }) {
    const { Range, Uri, ViewColumn, commands, workspace } = this.vscode
    const uri = Uri.file(path)
    try {
      const { type } = await workspace.fs.stat(uri)
      if (type & this.vscode.FileType.Directory) return false
      const from = Math.max((line || 1) - 1, 0)
      const selection = line ? new Range(from, 0, Math.max((endLine || line) - 1, from), Number.MAX_SAFE_INTEGER) : undefined
      const inTab = page.view.viewColumn !== undefined
      const viewColumn = inTab ? (page.view.viewColumn === ViewColumn.One ? ViewColumn.Two : ViewColumn.One) : ViewColumn.Active
      await commands.executeCommand('vscode.open', uri, { selection, viewColumn, preview: true })
      return true
    } catch {
      return false
    }
  }

  /** Put `text` in place of the unsaved one of an open file, if that is still `was`. */
  async putText({ path, was, text }) {
    const { Range, Uri, WorkspaceEdit, workspace } = this.vscode
    const document = await workspace.openTextDocument(Uri.file(path))
    const now = document.getText()
    if (now.replace(/\r\n/g, '\n') !== was) return false
    const edit = new WorkspaceEdit()
    edit.replace(document.uri, new Range(document.positionAt(0), document.positionAt(now.length)), text)
    return workspace.applyEdit(edit)
  }

  /** Show a document of its own in a tab, as a browser does with a new one. */
  async showHtml({ title, html }) {
    const panel = this.vscode.window.createWebviewPanel(
      'kohakuterrarium.app',
      String(title || 'KohakuTerrarium'),
      this.vscode.ViewColumn.Active,
      {
        enableScripts: true,
        retainContextWhenHidden: true,
        localResourceRoots: [],
      },
    )
    panel.webview.html = html
    return true
  }

  dispose() {
    this.openFile.dispose()
    this.marks.dispose()
  }
}

module.exports = { Editor }
