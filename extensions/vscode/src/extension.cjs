/* global KT_MADE -- the version of KT whose page is packed, put in by scripts/build.cjs */
const vscode = require('vscode')

const { Connection } = require('./host/connect/connection.cjs')
const { createFinder } = require('./host/connect/find.cjs')
const { Editor } = require('./host/editor/editor.cjs')
const { FixProblems } = require('./host/editor/problems.cjs')
const { Cookies } = require('./host/page/cookies.cjs')
const { Help } = require('./host/page/help.cjs')
const { Pages } = require('./host/page/view.cjs')
const { Status } = require('./host/status/status.cjs')

const VIEW = 'kohakuterrarium.chat'
const COOKIES_KEY = 'kohakuterrarium.cookies'
const KEPT = { retainContextWhenHidden: true }

function activate(context) {
  const t = (text, ...values) => vscode.l10n.t(text, ...values)
  const finder = createFinder({ vscode, context, t })
  const focusView = () => vscode.commands.executeCommand(`${VIEW}.focus`)
  const editor = new Editor(vscode, { t, focusView })
  const status = new Status(vscode, { t, focusView })
  const help = new Help({ vscode, finder, t, retry: () => pages.reload({ mayStart: true }) })
  const pages = new Pages({
    vscode,
    extensionUri: context.extensionUri,
    connection: new Connection(finder.find),
    cookies: new Cookies(context.secrets, COOKIES_KEY),
    editor,
    status,
    help,
    made: KT_MADE,
    t,
  })
  const command = (name, run) =>
    vscode.commands.registerCommand(`kohakuterrarium.${name}`, async (...args) => {
      try {
        await run(...args)
      } catch (error) {
        void vscode.window.showErrorMessage(`KohakuTerrarium: ${error.message}`)
      }
    })

  context.subscriptions.push(
    editor,
    status,
    vscode.window.registerWebviewViewProvider(VIEW, { resolveWebviewView: (view) => void pages.attach(view) }, { webviewOptions: KEPT }),
    vscode.languages.registerCodeActionsProvider({ scheme: 'file' }, new FixProblems(vscode, t), {
      providedCodeActionKinds: FixProblems.kinds(vscode),
    }),
    command('open', () => status.open()),
    command('openTab', () => {
      const panel = vscode.window.createWebviewPanel('kohakuterrarium.page', 'KohakuTerrarium', vscode.ViewColumn.Active, {
        ...KEPT,
        ...pages.options(),
      })
      panel.iconPath = vscode.Uri.joinPath(context.extensionUri, 'media', 'kohaku-icon.png')
      pages.attach(panel)
    }),
    command('ask', () => editor.ask()),
    command('fix', (range, said) => editor.ask(said ? { what: 'fix', about: said } : { what: 'fix' }, range)),
    command('explain', () => editor.ask({ what: 'explain' })),
    command('reload', () => pages.reload({ mayStart: true })),
    command('configure', async () => {
      if (await finder.chooseAddress()) pages.reload()
    }),
    command('useAutomaticDiscovery', async () => {
      await finder.findByItself()
      pages.reload({ mayStart: true })
    }),
  )
}

module.exports = { activate, deactivate() {} }
