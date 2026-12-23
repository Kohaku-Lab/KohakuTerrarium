/** Offers KT where VS Code shows an error or a warning. */

class FixProblems {
  static kinds = (vscode) => [vscode.CodeActionKind.QuickFix]

  constructor(vscode, t) {
    this.vscode = vscode
    this.t = t
  }

  provideCodeActions(document, _range, { diagnostics }) {
    if (!diagnostics.length) return []
    const { CodeAction, CodeActionKind, Range } = this.vscode
    const range = diagnostics.map((one) => one.range).reduce((all, one) => all.union(one))
    const lines = new Range(range.start.line, 0, range.end.line, document.lineAt(range.end.line).text.length)
    const action = new CodeAction(this.t('KohakuTerrarium: fix this problem'), CodeActionKind.QuickFix)
    action.diagnostics = [...diagnostics]
    action.command = {
      title: action.title,
      command: 'kohakuterrarium.fix',
      arguments: [lines, diagnostics.map(({ message }) => message).join('\n')],
    }
    return [action]
  }
}

module.exports = { FixProblems }
