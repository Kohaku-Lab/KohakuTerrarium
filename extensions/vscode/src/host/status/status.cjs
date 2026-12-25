/** What VS Code shows of KT outside its pages: the status bar, a badge at the view, and messages. */

const OPEN = 'kohakuterrarium.open'
// `held`: somebody stands still for one of those that wait.
const NOTHING = { waiting: 0, held: true, failed: 0, running: 0, finished: 0 }

class Status {
  /** `focusView()` shows the view in the side bar. */
  constructor(vscode, { t, focusView }) {
    Object.assign(this, { vscode, t, focusView })
    this.pages = new Set()
    // The page whose counts are shown; each follows the same KT.
    this.latest = null
    // By page: how much waits, works, failed and is done.
    this.told = new WeakMap()
    this.item = vscode.window.createStatusBarItem('kohakuterrarium.status', vscode.StatusBarAlignment.Right, 90)
    this.item.name = 'KohakuTerrarium'
    this.item.command = OPEN
    this.draw()
    this.item.show()
  }

  /** `page` is up. */
  joined(page) {
    this.pages.add(page)
    this.latest = page
    this.draw()
  }

  left(page) {
    this.pages.delete(page)
    if (this.latest !== page) return
    this.latest = [...this.pages].at(-1) || null
    this.draw()
  }

  /** Take what `page` says of KT; false when it is something else. */
  take(page, message) {
    switch (message.kt) {
      case 'status':
        this.told.set(page, { ...NOTHING, ...message.counts })
        if (page === this.latest) this.draw()
        return true
      case 'notify':
        void this.notify(page, message)
        return true
      default:
        return false
    }
  }

  counts() {
    return this.told.get(this.latest) || NOTHING
  }

  /** The counts in words, one line each. */
  words() {
    const { waiting, failed, running, finished } = this.counts()
    const { t } = this
    return [
      waiting && t('Waiting for you: {0}', waiting),
      running && t('Working: {0}', running),
      failed && t('Failed: {0}', failed),
      finished && t('Done, not looked at: {0}', finished),
    ].filter(Boolean)
  }

  draw() {
    const { waiting, held, running } = this.counts()
    const { MarkdownString, ThemeColor } = this.vscode
    this.item.text = waiting ? `$(question) KT ${waiting}` : running ? `$(sync~spin) KT ${running}` : 'KT'
    this.item.backgroundColor = waiting && held ? new ThemeColor('statusBarItem.warningBackground') : undefined
    const words = this.words()
    this.item.tooltip = new MarkdownString(['**KohakuTerrarium**', ...words].join('\n\n'))
    this.item.accessibilityInformation = { label: ['KohakuTerrarium', ...words].join(', ') }
    for (const { view } of this.pages)
      if ('badge' in view) view.badge = waiting ? { value: waiting, tooltip: this.t('Waiting for you: {0}', waiting) } : undefined
  }

  /** Tell the user of something in KT they do not have before them. */
  async notify(page, { id, text }) {
    if (page !== this.latest) return
    const inSight = this.vscode.window.state.focused && [...this.pages].some(({ view }) => view.visible)
    if (inSight) return
    const show = this.t('Show')
    const picked = await this.vscode.window.showInformationMessage(`KohakuTerrarium: ${text}`, show)
    if (picked !== show) return
    await this.reveal(page)
    void page.post({ kt: 'notified', id })
  }

  reveal({ view }) {
    if (view.reveal) return view.reveal()
    return view.show ? view.show() : this.focusView()
  }

  /** Show the page, at what waits first; without one the view opens. */
  async open() {
    const page = this.latest
    if (!page) return this.focusView()
    await this.reveal(page)
    void page.post({ kt: 'attend' })
  }

  dispose() {
    this.item.dispose()
  }
}

module.exports = { Status }
