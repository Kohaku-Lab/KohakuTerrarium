/** Which file and lines of the editor a message is about. */

// More than a reference keeps of the lines; the page cuts it and says so.
const MOST_TEXT = 8000

const isFile = (document) => document.uri.scheme === 'file'

/** `{path, lines, text, unsaved}` of `editor`; without a selection there are no lines. */
function placeOf(editor, selection = editor.selection) {
  const { document } = editor
  const place = { path: document.uri.fsPath, unsaved: document.isDirty }
  if (selection.isEmpty) return place
  const { start, end } = selection
  // A selection that ends before the first character of a line does not hold that line.
  const last = end.character === 0 && end.line > start.line ? end.line - 1 : end.line
  const lines = []
  let size = 0
  for (let n = start.line; n <= last && size <= MOST_TEXT; n++) {
    const { text } = document.lineAt(n)
    lines.push(text)
    size += text.length + 1
  }
  return { ...place, lines: [start.line + 1, last + 1], text: lines.join('\n') }
}

/**
 * Tells `report(place)` of the file the user looks at, and null when there is none.
 * A press into KT's own view leaves it as it was, as long as the file is still in sight.
 */
class OpenFile {
  constructor(vscode, report, { delay = 150 } = {}) {
    this.vscode = vscode
    this.report = report
    this.delay = delay
    this.timer = null
    this.last = null
    this.said = 'null'
    const soon = () => this.soon()
    const { window, workspace } = vscode
    this.parts = [
      window.onDidChangeActiveTextEditor(soon),
      window.onDidChangeTextEditorSelection(soon),
      window.onDidChangeVisibleTextEditors(soon),
      workspace.onDidChangeTextDocument(soon),
      workspace.onDidSaveTextDocument(soon),
    ]
  }

  soon() {
    clearTimeout(this.timer)
    this.timer = setTimeout(() => this.look(), this.delay)
  }

  now() {
    const { activeTextEditor, visibleTextEditors } = this.vscode.window
    if (activeTextEditor && isFile(activeTextEditor.document)) this.last = activeTextEditor
    else if (!visibleTextEditors.includes(this.last)) this.last = null
    return this.last && placeOf(this.last)
  }

  look() {
    const place = this.now()
    const said = JSON.stringify(place)
    if (said === this.said) return
    this.said = said
    this.report(place)
  }

  dispose() {
    clearTimeout(this.timer)
    for (const part of this.parts) part.dispose()
  }
}

module.exports = { OpenFile, isFile, placeOf }
