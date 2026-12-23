/** What a view says while there is no KT to show, and the ways out it offers. */

const os = require('node:os')
const path = require('node:path')

const { joinReturningApp } = require('../connect/app.cjs')
const { runFolder } = require('../connect/folders.cjs')
const { findCommand, installer, start } = require('../connect/program.cjs')

const GUIDE = 'https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/docs/en/guides/vscode.md'

/** The computer a remote window or one in the browser works on, or "" for the one of the user. */
function remotePlace({ remoteName }) {
  if (!remoteName) return ''
  if (remoteName === 'wsl') return `WSL (${process.env.WSL_DISTRO_NAME || os.hostname()})`
  if (remoteName === 'ssh-remote') return `${os.hostname()} (SSH)`
  // In the browser it is the address in place of a kind.
  return /[.:]/.test(remoteName) ? os.hostname() : `${os.hostname()} (${remoteName})`
}

class Help {
  /** `finder` as from `createFinder`; `retry()` shows every page anew. */
  constructor({ vscode, finder, t, retry }) {
    Object.assign(this, { vscode, finder, t, retry })
    this.starting = null
    this.installing = false
  }

  settings() {
    return this.vscode.workspace.getConfiguration('kohakuterrarium')
  }

  command() {
    return findCommand({ chosen: this.settings().get('command') || '' })
  }

  /**
   * Whether opening a page may start KT: there is none, and the user asks for no other one.
   * After the one of the desktop app only a press does, as the app may be starting again.
   */
  mayStart(error) {
    return (
      error.code === 'KT_NOT_RUNNING' &&
      !this.finder.given() &&
      !this.finder.wasApp() &&
      this.settings().get('startAutomatically') !== false
    )
  }

  /**
   * Start KT, once for all pages; false when it is not installed. With `byItself` nobody
   * pressed for it, and the desktop app goes first when it is only starting again.
   */
  start({ byItself = false } = {}) {
    const run = async () => {
      if (byItself && (await joinReturningApp())) return true
      const command = await this.command()
      if (command) await start(command)
      return Boolean(command)
    }
    this.starting ??= run().finally(() => (this.starting = null))
    return this.starting
  }

  /** `{lines, detail, buttons}` for a view: KT is on its way. */
  waiting() {
    return { lines: [this.t('Starting KohakuTerrarium…')], busy: true }
  }

  /** `{lines, detail, buttons}` for a view that could not be connected because of `error`. */
  async about(error, { failedStart = false } = {}) {
    const { t } = this
    const again = { id: 'reload', text: t('Try Again') }
    const address = { id: 'address', text: t('Use Another Address') }
    if (this.installing) return { lines: [t('Installing KohakuTerrarium. The terminal below shows how far it is.')], busy: true }
    if (failedStart)
      return {
        lines: [t('KohakuTerrarium did not start.')],
        detail: error.message,
        buttons: [again, { id: 'log', text: t('Open the Log') }, address],
      }
    const given = this.finder.given()
    if (given)
      return {
        lines: [t('KohakuTerrarium does not answer at {0}.', given)],
        buttons: [again, address, { id: 'automatic', text: t('Find It by Itself') }],
      }
    if (error.code !== 'KT_NOT_RUNNING')
      return { lines: [t('KohakuTerrarium could not be connected.')], detail: error.message, buttons: [again, address] }

    const place = remotePlace(this.vscode.env)
    const there = place
      ? [t('This window works on {0}, so KohakuTerrarium has to run there. One on your own computer does not reach its files.', place)]
      : []
    const app = this.finder.wasApp()
    const why = app
      ? [
          t('The KohakuTerrarium app does not answer.'),
          t('It was closed or is starting again. You can also use KohakuTerrarium without it.'),
        ]
      : []
    const last = app ? again : address
    if (await this.command())
      return {
        lines: app ? why : [t('KohakuTerrarium is not running.'), ...there],
        buttons: [{ id: 'start', text: t('Start KohakuTerrarium') }, last],
      }
    return {
      lines: [
        ...(app ? why : [t('KohakuTerrarium is not installed yet.'), ...there]),
        t('The button runs this line in a terminal. It installs for your user only.'),
      ],
      detail: installer().line,
      buttons: [{ id: 'install', text: t('Install KohakuTerrarium') }, { id: 'guide', text: t('Other Ways') }, last],
    }
  }

  /** Run the one-line install where the user sees it, and show KT when it is done. */
  async install() {
    if (this.installing) return
    const { ProcessExecution, Task, TaskPanelKind, TaskRevealKind, TaskScope, tasks } = this.vscode
    const { file, args } = installer()
    // The page has a first-run guide of its own, so the one in the terminal stays closed.
    const run = new ProcessExecution(file, args, { env: { KT_NO_SETUP: '1' }, cwd: os.homedir() })
    const task = new Task({ type: 'kohakuterrarium' }, TaskScope.Global, this.t('Install KohakuTerrarium'), 'KohakuTerrarium', run, [])
    task.presentationOptions = { reveal: TaskRevealKind.Always, panel: TaskPanelKind.Dedicated, clear: true }
    this.installing = true
    let ending
    const ended = new Promise((resolve) => (ending = tasks.onDidEndTask(({ execution }) => execution.task.name === task.name && resolve())))
    try {
      await tasks.executeTask(task)
      this.retry()
      await ended
    } finally {
      ending.dispose()
      this.installing = false
      this.retry()
    }
  }

  /** What a press of the button `id` does; false when it is none of these. */
  async press(id) {
    const { commands, env, Uri, window } = this.vscode
    switch (id) {
      case 'install':
        await this.install()
        return true
      case 'guide':
        await env.openExternal(Uri.parse(GUIDE))
        return true
      case 'log':
        await window.showTextDocument(Uri.file(path.join(runFolder(), 'web.log')))
        return true
      case 'address':
        await commands.executeCommand('kohakuterrarium.configure')
        return true
      case 'automatic':
        await commands.executeCommand('kohakuterrarium.useAutomaticDiscovery')
        return true
      default:
        return false
    }
  }
}

module.exports = { Help }
