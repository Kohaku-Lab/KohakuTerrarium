/**
 * The second conversation shown beside the active one (`secondTab`), chosen
 * per session and saved with its tabs. `secondTabShown` says whether the page
 * has room for it now; only then does it count as read.
 */

export const secondTabActions = {
  /** Show `tab` beside the active conversation. */
  openSecondTab(tab) {
    if (!tab || tab === this.activeTab) return
    this._addTab(tab)
    this.secondTab = tab
    if (this.secondTabShown) delete this.unreadCounts[tab]
    this._saveTabs()
    this.ensureVisibleHistory(tab)
  },

  closeSecondTab() {
    this.secondTab = null
    this._saveTabs()
  },

  /** Record whether the second conversation is on screen; showing it reads it. */
  setSecondTabShown(shown) {
    this.secondTabShown = shown
    if (shown && this.secondTab) delete this.unreadCounts[this.secondTab]
  },

  /** Activating the second conversation leaves the former active one beside it. */
  _keepSecondTabApart(nextActive) {
    if (nextActive && nextActive === this.secondTab) this.secondTab = this.activeTab
  },
}
