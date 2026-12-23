/**
 * Lines creatures changed, shown in VS Code's own editor. The page knows the changes and
 * finds them in the texts it gets from here; undoing one is its work too.
 */

const { isFile } = require('./place.cjs')

const MOST_TEXT = 1024 * 1024
const REVEAL = 'kohakuterrarium.showBefore'
const UNDO = 'kohakuterrarium.undoChange'

const keyOf = (path) => (process.platform === 'win32' ? path.replace(/\\/g, '/').toLowerCase() : path)

class ChangeMarks {
  /** `tell(message)` reaches the page that sent the paths. */
  constructor(vscode, tell, { t, delay = 150 }) {
    Object.assign(this, { vscode, tell, t, delay })
    this.watched = new Set()
    // By path key: `{version, marks}`, a mark being `{id, from, to, by, before}` with lines from 1.
    this.found = new Map()
    this.timer = null
    this.lenses = new vscode.EventEmitter()
    const color = (name) => new vscode.ThemeColor(name)
    this.changed = vscode.window.createTextEditorDecorationType({
      isWholeLine: true,
      backgroundColor: color('diffEditor.insertedLineBackground'),
      overviewRulerColor: color('editorGutter.addedBackground'),
      borderColor: color('editorGutter.addedBackground'),
      borderStyle: 'solid',
      borderWidth: '0 0 0 2px',
    })
    this.gone = vscode.window.createTextEditorDecorationType({
      isWholeLine: true,
      overviewRulerColor: color('editorGutter.deletedBackground'),
      borderColor: color('editorGutter.deletedBackground'),
      borderStyle: 'solid',
      borderWidth: '0 0 1px 0',
    })
    const soon = () => this.soon()
    this.parts = [
      this.lenses,
      this.changed,
      this.gone,
      vscode.window.onDidChangeVisibleTextEditors(soon),
      vscode.workspace.onDidChangeTextDocument(soon),
      vscode.workspace.onDidSaveTextDocument(soon),
      vscode.languages.registerCodeLensProvider(
        { scheme: 'file' },
        { onDidChangeCodeLenses: this.lenses.event, provideCodeLenses: (d) => this.lensesOf(d) },
      ),
      vscode.commands.registerCommand(UNDO, (path, id) => this.tell({ kt: 'undo', path, id })),
      vscode.commands.registerCommand(REVEAL, (path, id) => this.showBefore(path, id)),
      vscode.workspace.registerTextDocumentContentProvider('kohakuterrarium-before', { provideTextDocumentContent: ({ query }) => query }),
    ]
  }

  /** The files creatures changed; the texts of those that are open go to the page. */
  watch(paths) {
    this.watched = new Set(paths.map(keyOf))
    for (const key of this.found.keys()) if (!this.watched.has(key)) this.found.delete(key)
    this.send()
    this.draw()
  }

  soon() {
    clearTimeout(this.timer)
    this.timer = setTimeout(() => this.send(), this.delay)
    this.draw()
  }

  documents() {
    const open = this.vscode.window.visibleTextEditors.map(({ document }) => document)
    return [...new Set(open)].filter((one) => isFile(one) && this.watched.has(keyOf(one.uri.fsPath)))
  }

  /** The text of `document` on disk; null when it is as shown or cannot be read. */
  async savedText(document) {
    if (!document.isDirty) return null
    try {
      return new TextDecoder().decode(await this.vscode.workspace.fs.readFile(document.uri)).replace(/\r\n/g, '\n')
    } catch {
      return null
    }
  }

  async send() {
    for (const document of this.documents()) {
      const saved = await this.savedText(document)
      const text = document.getText()
      if (text.length > MOST_TEXT) continue
      this.tell({
        kt: 'text',
        path: document.uri.fsPath,
        text: text.replace(/\r\n/g, '\n'),
        version: document.version,
        unsaved: document.isDirty,
        saved,
      })
    }
  }

  /** What the page found in the text of `path` when it was at `version`. */
  mark({ path, version, marks }) {
    this.found.set(keyOf(path), { version, marks })
    this.draw()
  }

  marksOf(document) {
    const found = this.found.get(keyOf(document.uri.fsPath))
    return found?.version === document.version ? found.marks : null
  }

  draw() {
    const { Range } = this.vscode
    for (const editor of this.vscode.window.visibleTextEditors) {
      const { document } = editor
      if (!isFile(document)) continue
      const known = this.found.has(keyOf(document.uri.fsPath))
      const marks = this.marksOf(document)
      // Until the new text was looked through VS Code moves what is drawn along.
      if (known && !marks) continue
      const lines = (one) => new Range(Math.max(one.from - 1, 0), 0, Math.max(one.to - 1, 0), 0)
      editor.setDecorations(this.changed, (marks || []).filter((one) => one.to >= one.from).map(lines))
      editor.setDecorations(
        this.gone,
        (marks || []).filter((one) => one.to < one.from).map((one) => new Range(Math.max(one.to - 1, 0), 0, Math.max(one.to - 1, 0), 0)),
      )
    }
    this.lenses.fire()
  }

  lensesOf(document) {
    const { CodeLens, Range } = this.vscode
    return (this.marksOf(document) || []).flatMap(({ id, from, to, by, before }) => {
      const line = Math.min(Math.max(from - 1, 0), document.lineCount - 1)
      const at = new Range(line, 0, line, 0)
      const path = document.uri.fsPath
      const who = to < from ? this.t('{0} removed lines here', by) : this.t('{0} changed this', by)
      return [
        new CodeLens(at, { title: `${who} · ${this.t('Undo')}`, command: UNDO, arguments: [path, id] }),
        ...(before ? [new CodeLens(at, { title: this.t('What stood here'), command: REVEAL, arguments: [path, id] })] : []),
      ]
    })
  }

  /** Compare the text before the change `id` with the one there is now. */
  async showBefore(path, id) {
    const { Uri, workspace, commands } = this.vscode
    const uri = Uri.file(path)
    const document = await workspace.openTextDocument(uri)
    const mark = this.marksOf(document)?.find((one) => one.id === id)
    if (!mark) return
    const lines = document.getText().replace(/\r\n/g, '\n').split('\n')
    const gone = mark.to < mark.from
    lines.splice(
      gone ? Math.max(mark.to, 0) : mark.from - 1,
      gone ? 0 : mark.to - mark.from + 1,
      ...mark.before.replace(/\n$/, '').split('\n'),
    )
    const before = Uri.from({ scheme: 'kohakuterrarium-before', path: uri.path, query: lines.join('\n') })
    await commands.executeCommand('vscode.diff', before, uri, this.t('{0}: before {1} changed it', uri.path.split('/').pop(), mark.by))
  }

  dispose() {
    clearTimeout(this.timer)
    for (const part of this.parts) part.dispose()
  }
}

module.exports = { ChangeMarks, keyOf }
