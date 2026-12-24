const assert = require('node:assert/strict')
const test = require('node:test')

const { Editor } = require('../../src/host/editor/editor.cjs')

const LINES = ['def total():', '    price = 0', '    return price']

class Range {
  constructor(start, end) {
    if (!start || !end) throw new Error('Invalid arguments')
    Object.assign(this, { start, end, isEmpty: start.line === end.line && start.character === end.character })
  }
}
class Selection extends Range {}

const at = (line, character) => ({ line, character })

/** VS Code with one file open and `selection` in it; what else is called does nothing. */
function vscodeWith(selection) {
  const nothing = () => ({ dispose() {} })
  const rest = (own) => new Proxy(own, { get: (all, name) => all[name] ?? nothing })
  const editor = {
    selection,
    document: { uri: { scheme: 'file', fsPath: '/shop/cart.py' }, isDirty: false, lineAt: (n) => ({ text: LINES[n] }) },
  }
  return {
    Range,
    Selection,
    EventEmitter: class {},
    ThemeColor: class {},
    window: rest({ activeTextEditor: editor, visibleTextEditors: [editor] }),
    workspace: rest({}),
    languages: rest({}),
    commands: rest({}),
  }
}

test('a repair is asked for the selected lines from the menu, and for the reported ones from a quick fix', async () => {
  const heard = []
  const editor = new Editor(vscodeWith(new Selection(at(1, 0), at(2, 0))), { t: (text) => text, focusView: async () => {} })
  editor.joined({ post: async (message) => heard.push(message) })

  // What VS Code hands to a command of the context menu.
  await editor.fix({ scheme: 'file', fsPath: '/shop/cart.py' }, { groupId: 0 })
  assert.deepEqual(heard.at(-1), {
    kt: 'ask',
    file: { path: '/shop/cart.py', unsaved: false, lines: [2, 2], text: LINES[1] },
    say: { what: 'fix' },
  })

  await editor.fix(new Range(at(2, 0), at(2, 16)), 'price is not defined')
  assert.deepEqual(heard.at(-1).file.lines, [3, 3])
  assert.deepEqual(heard.at(-1).say, { what: 'fix', about: 'price is not defined' })
})
